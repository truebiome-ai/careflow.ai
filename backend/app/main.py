# pyright: reportMissingImports=false
from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlmodel import SQLModel, Field, Session, create_engine, select
from datetime import datetime
from typing import Optional, Tuple, List
import os, csv, io, re, statistics
from io import BytesIO
from pdfminer.high_level import extract_text as pdf_extract_text

# ---------- Config ----------
STORAGE_DIR = "app/storage"
DB_URL = "sqlite:///app/storage/app.db"
os.makedirs(STORAGE_DIR, exist_ok=True)
os.makedirs(os.path.join(STORAGE_DIR, "receipts"), exist_ok=True)
os.makedirs(os.path.join(STORAGE_DIR, "registers"), exist_ok=True)

engine = create_engine(DB_URL, connect_args={"check_same_thread": False})

# ---------- Models (explicit names avoid reload issues) ----------
class RegisterRow(SQLModel, table=True):
    __tablename__ = "register_rows"
    __table_args__ = {"extend_existing": True}

    id: Optional[int] = Field(default=None, primary_key=True)
    register_date: datetime
    location: str
    cashier: Optional[str] = None
    total: float
    source_file: str

class Receipt(SQLModel, table=True):
    __tablename__ = "receipts"
    __table_args__ = {"extend_existing": True}

    id: Optional[int] = Field(default=None, primary_key=True)
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)
    filename: str
    person_id: Optional[str] = None
    notes: Optional[str] = None
    path: str

# ---------- App ----------
app = FastAPI(title="Sevita-AI Backend (MVP+AI-lite)", version="0.2.0")

def get_session():
    with Session(engine) as session:
        yield session

@app.on_event("startup")
def startup():
    SQLModel.metadata.create_all(engine)

@app.get("/health")
def health():
    return {"ok": True, "time": datetime.utcnow().isoformat()}

def extract_text_from_file(file_bytes: bytes, filename: str) -> str:
    """
    Extract text from PDFs and images.
    Order:
      1) pdfminer (text-based PDFs)
      2) PyMuPDF (some PDFs render better)
      3) Tesseract OCR (image-only PDFs / JPG / PNG)
    """
    import io
    name = (filename or "").lower()
    text = ""

    # --- PDF path ---
    if name.endswith(".pdf"):
        # 1) pdfminer
        try:
            from pdfminer.high_level import extract_text as _pdf_extract_text  # local import
            text = _pdf_extract_text(io.BytesIO(file_bytes)) or ""
        except Exception:
            text = ""

        # 2) PyMuPDF fallback
        if not text.strip():
            try:
                import fitz  # PyMuPDF
                with fitz.open(stream=file_bytes, filetype="pdf") as doc:
                    text = "\n".join(page.get_text("text") for page in doc)
            except Exception:
                text = ""

        # 3) OCR fallback (image-only PDF pages)
        if not text.strip():
            try:
                import fitz
                from PIL import Image
                import pytesseract
                with fitz.open(stream=file_bytes, filetype="pdf") as doc:
                    chunks = []
                    for page in doc:
                        pix = page.get_pixmap(alpha=False)
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        chunks.append(pytesseract.image_to_string(img))
                    text = "\n".join(chunks)
            except Exception:
                pass

    # --- Image path (JPG/PNG) ---
    elif name.endswith((".png", ".jpg", ".jpeg")):
        try:
            from PIL import Image
            import pytesseract
            image = Image.open(io.BytesIO(file_bytes)).convert("RGB")
            text = pytesseract.image_to_string(image)
        except Exception:
            text = ""

    # Clean control chars some PDFs include
    return text.replace("\x0c", "").replace("\f", "").strip()

# Looser patterns to survive weird PDF spacing/punctuation
PERSON_RULES = {
    r"\bana\b": "ANA",
    r"\bjack\b": "JACK",
    r"client\s*id[^0-9A-Za-z]*(\w+)": r"\1",   # e.g. Client ID: 302
    r"\bid[^0-9A-Za-z]*(\d{2,})": r"\1",       # e.g. ID: 302
}

def infer_person_id(extracted_text: str) -> Optional[str]:
    text = extracted_text.lower()
    for pattern, value in PERSON_RULES.items():
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            if "\\" in value:  # use capture if provided
                try:
                    return m.expand(value)
                except Exception:
                    pass
            return value
    return None

def extract_total(extracted_text: str) -> Optional[float]:
    """
    Try to find the TOTAL line (handles commas, spaces).
    Examples it will match:
      TOTAL 13.58
      Total: $13.58
      Grand Total .... 1,234.00
    """
    text = extracted_text.lower()
    # Prefer "grand total" then "total"
    patterns = [
        r"grand\s*total[^0-9]*([0-9][0-9,]*\.\d{2})",
        r"\btotal[^0-9]*([0-9][0-9,]*\.\d{2})",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            try:
                val = m.group(1).replace(",", "")
                return float(val)
            except Exception:
                continue
    return None

def extract_date(extracted_text: str) -> Optional[str]:
    """
    Grab a YYYY-MM-DD or MM/DD/YYYY or similar.
    Returns ISO-like 'YYYY-MM-DD' string if possible.
    """
    t = extracted_text
    # YYYY-MM-DD
    m = re.search(r"\b(20\d{2})[-/\.](\d{1,2})[-/\.](\d{1,2})\b", t)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{y:04d}-{mo:02d}-{d:02d}"
    # MM/DD/YYYY
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b", t)
    if m:
        mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{y:04d}-{mo:02d}-{d:02d}"
    return None

def detect_ebt(extracted_text: str) -> bool:
    return bool(re.search(r"\b(ebt|snap)\b", extracted_text, re.IGNORECASE))

def registers_stats(session: Session, sample: int = 50) -> Tuple[Optional[float], Optional[float], List[float]]:
    rows = session.exec(
        select(RegisterRow.total).order_by(RegisterRow.register_date.desc()).limit(sample)
    ).all()
    vals = [float(v[0] if isinstance(v, tuple) else v) for v in rows if v is not None]
    if len(vals) >= 2:
        mean = statistics.mean(vals)
        stdev = statistics.pstdev(vals)  # population stdev to be stable with small samples
        return mean, stdev, vals
    elif len(vals) == 1:
        return vals[0], 0.0, vals
    else:
        return None, None, []

def anomaly_message(receipt_total: Optional[float], mean: Optional[float], stdev: Optional[float]) -> Optional[str]:
    if receipt_total is None or mean is None or stdev is None:
        return None
    # Flag if more than ~2.5 std devs away
    if stdev == 0:
        return None
    z = (receipt_total - mean) / stdev
    if abs(z) >= 2.5:
        direction = "higher" if z > 0 else "lower"
        return f"Anomaly: receipt total ${receipt_total:.2f} is {abs(z):.1f}σ {direction} than register typical (${mean:.2f}±{stdev:.2f})."
    return None

def build_ai_notes(extracted_text: str,
                   person_auto: Optional[str],
                   total_auto: Optional[float],
                   date_auto: Optional[str],
                   ebt: bool,
                   anomaly: Optional[str]) -> str:
    parts = []
    if person_auto:
        parts.append(f"AI person_id: {person_auto}")
    if total_auto is not None:
        parts.append(f"AI total: ${total_auto:.2f}")
    if date_auto:
        parts.append(f"AI date: {date_auto}")
    if ebt:
        parts.append("EBT detected")
    if anomaly:
        parts.append(anomaly)
    # Add a short snippet of the text (first 200 chars)
    snippet = extracted_text.strip().replace("\n", " ")
    if snippet:
        snippet = (snippet[:200] + "…") if len(snippet) > 200 else snippet
        parts.append(f"Text: {snippet}")
    return " | ".join(parts) if parts else ""

# ---------- Registers ----------
@app.post("/registers/upload")
async def upload_register(file: UploadFile = File(...), session: Session = Depends(get_session)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a CSV (XLSX coming soon).")

    raw = await file.read()
    text = raw.decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))

    imported = 0
    for row in reader:
        try:
            d = row.get("date") or row.get("Date") or row.get("register_date")
            loc = row.get("location") or row.get("Location") or "Unknown"
            cashier = row.get("cashier") or row.get("Cashier")
            total = row.get("total") or row.get("Total")

            register_date = datetime.fromisoformat(d) if d else datetime.utcnow()
            total = float(total) if total not in (None, "") else 0.0

            session.add(RegisterRow(
                register_date=register_date,
                location=loc,
                cashier=cashier,
                total=total,
                source_file=file.filename
            ))
            imported += 1
        except Exception:
            continue

    session.commit()

    out_path = os.path.join(STORAGE_DIR, "registers", f"{datetime.utcnow().timestamp()}_{file.filename}")
    with open(out_path, "wb") as f:
        f.write(raw)

    return {"status": "ok", "imported": imported}

@app.get("/registers")
def list_registers(limit: int = 100, session: Session = Depends(get_session)):
    rows = session.exec(select(RegisterRow).order_by(RegisterRow.register_date.desc()).limit(limit)).all()
    return [
        {
            "id": r.id,
            "register_date": r.register_date.isoformat(),
            "location": r.location,
            "cashier": r.cashier,
            "total": r.total,
            "source_file": r.source_file
        }
        for r in rows
    ]

# ---------- Receipts (AI-lite) ----------
@app.post("/receipts/upload")
async def upload_receipt(
    file: UploadFile = File(...),
    person_id: Optional[str] = Form(default=None),
    notes: Optional[str] = Form(default=None),
    session: Session = Depends(get_session)
):
    content = await file.read()

    # 1) Extract text (PDFs supported)
    extracted = extract_text_from_file(content, file.filename)

    # 2) AI inferences
    auto_person = person_id or infer_person_id(extracted)
    total_auto = extract_total(extracted)
    date_auto = extract_date(extracted)
    ebt_flag = detect_ebt(extracted)

    # 3) Compare to register stats for anomaly flag
    mean, stdev, _vals = registers_stats(session, sample=50)
    anomaly = anomaly_message(total_auto, mean, stdev)

    # 4) Save file
    fname = f"{datetime.utcnow().timestamp()}_{file.filename}"
    path = os.path.join(STORAGE_DIR, "receipts", fname)
    with open(path, "wb") as f:
        f.write(content)

    # 5) Notes logic: if user passed notes, keep them; else auto-compose notes
    final_notes = notes if notes else build_ai_notes(extracted, auto_person, total_auto, date_auto, ebt_flag, anomaly)

    rec = Receipt(filename=file.filename, person_id=auto_person, notes=final_notes, path=path)
    session.add(rec)
    session.commit()
    session.refresh(rec)

    return {
        "id": rec.id,
        "filename": rec.filename,
        "uploaded_at": rec.uploaded_at.isoformat(),
        "person_id": rec.person_id,
        "notes": rec.notes,
        "ai": {
            "extracted_text_present": bool(extracted),
            "auto_person_applied": (auto_person is not None) and (auto_person != person_id),
            "total_extracted": total_auto,
            "date_extracted": date_auto,
            "ebt_detected": ebt_flag,
            "register_mean": mean,
            "register_stdev": stdev,
            "anomaly": anomaly
        }
    }

# ---------- Minimal dashboard ----------
@app.get("/", response_class=HTMLResponse)
def dashboard(session: Session = Depends(get_session)):
    regs = session.exec(select(RegisterRow).order_by(RegisterRow.register_date.desc()).limit(20)).all()
    recs = session.exec(select(Receipt).order_by(Receipt.uploaded_at.desc()).limit(20)).all()

    regs_html = "".join(
        f"<tr><td>{r.id}</td><td>{r.register_date}</td><td>{r.location}</td><td>{r.cashier or ''}</td><td>{r.total}</td></tr>"
        for r in regs
    )
    recs_html = "".join(
        f"<tr><td>{r.id}</td><td>{r.uploaded_at}</td><td>{r.filename}</td><td>{r.person_id or ''}</td><td>{(r.notes or '')[:120]}</td></tr>"
        for r in recs
    )

    return f"""
    <html>
      <head><title>Tracker</title></head>
      <body>
        <h1>Sevita-AI Tracker (MVP+AI-lite)</h1>
        <p><a href="/docs">API Docs</a> • <a href="/health">Health</a></p>

        <h2>Recent Registers</h2>
        <table border="1" cellpadding="6" cellspacing="0">
          <tr><th>ID</th><th>Date</th><th>Location</th><th>Cashier</th><th>Total</th></tr>
          {regs_html}
        </table>

        <h2>Recent Receipts</h2>
        <table border="1" cellpadding="6" cellspacing="0">
          <tr><th>ID</th><th>Uploaded</th><th>Filename</th><th>Person ID</th><th>Notes (preview)</th></tr>
          {recs_html}
        </table>

        <p>Use <code>POST /registers/upload</code> (CSV) and <code>POST /receipts/upload</code> (file form) to add data.</p>
      </body>
    </html>
    """
