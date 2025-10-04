# app/main.py — SINGLE-FILE MVP (receipts + registers + dashboard)
# Run with: uvicorn app.main:app --reload

from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlmodel import SQLModel, Field, Session, create_engine, select
from datetime import datetime
from typing import Optional
import os, csv, io

# ---------- Config (kept simple) ----------
STORAGE_DIR = "app/storage"
DB_URL = "sqlite:///app/storage/app.db"
os.makedirs(STORAGE_DIR, exist_ok=True)
os.makedirs(os.path.join(STORAGE_DIR, "receipts"), exist_ok=True)
os.makedirs(os.path.join(STORAGE_DIR, "registers"), exist_ok=True)

engine = create_engine(DB_URL, connect_args={"check_same_thread": False})

# ---------- Models ----------
class RegisterRow(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    register_date: datetime
    location: str
    cashier: Optional[str] = None
    total: float
    source_file: str

class Receipt(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)
    filename: str
    person_id: Optional[str] = None
    notes: Optional[str] = None
    path: str

# ---------- App ----------
app = FastAPI(title="Sevita-AI Backend (MVP)", version="0.1.0")

def get_session():
    with Session(engine) as session:
        yield session

@app.on_event("startup")
def startup():
    SQLModel.metadata.create_all(engine)

@app.get("/health")
def health():
    return {"ok": True, "time": datetime.utcnow().isoformat()}

# ---------- Registers ----------
@app.post("/registers/upload")
async def upload_register(file: UploadFile = File(...), session: Session = Depends(get_session)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a CSV (we’ll add XLSX later).")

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
            # skip bad rows in MVP
            continue

    session.commit()

    # Save raw file copy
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

# ---------- Receipts ----------
@app.post("/receipts/upload")
async def upload_receipt(
    file: UploadFile = File(...),
    person_id: Optional[str] = Form(default=None),
    notes: Optional[str] = Form(default=None),
    session: Session = Depends(get_session)
):
    content = await file.read()
    fname = f"{datetime.utcnow().timestamp()}_{file.filename}"
    path = os.path.join(STORAGE_DIR, "receipts", fname)
    with open(path, "wb") as f:
        f.write(content)

    rec = Receipt(filename=file.filename, person_id=person_id, notes=notes, path=path)
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return {
        "id": rec.id,
        "filename": rec.filename,
        "uploaded_at": rec.uploaded_at.isoformat(),
        "person_id": rec.person_id,
        "notes": rec.notes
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
        f"<tr><td>{r.id}</td><td>{r.uploaded_at}</td><td>{r.filename}</td><td>{r.person_id or ''}</td><td>{r.notes or ''}</td></tr>"
        for r in recs
    )

    return f"""
    <html>
      <head><title>Tracker</title></head>
      <body>
        <h1>Sevita-AI Tracker (MVP)</h1>
        <p><a href="/docs">API Docs</a> • <a href="/health">Health</a></p>

        <h2>Recent Registers</h2>
        <table border="1" cellpadding="6" cellspacing="0">
          <tr><th>ID</th><th>Date</th><th>Location</th><th>Cashier</th><th>Total</th></tr>
          {regs_html}
        </table>

        <h2>Recent Receipts</h2>
        <table border="1" cellpadding="6" cellspacing="0">
          <tr><th>ID</th><th>Uploaded</th><th>Filename</th><th>Person ID</th><th>Notes</th></tr>
          {recs_html}
        </table>
        <p>Use <code>POST /registers/upload</code> (CSV) and <code>POST /receipts/upload</code> (file form) to add data.</p>
      </body>
    </html>
    """
