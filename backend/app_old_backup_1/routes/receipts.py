import re
from typing import Optional, Dict

# Very naive parser for MVP. Replace with Google Vision later.

def parse_receipt(text_hint: str = "", filename: str = "") -> Dict[str, Optional[str]]:
    amt = None
    m = re.search(r"(\d+)[\.,](\d{2})", text_hint or filename)
    if m:
        amt = int(m.group(1)) * 100 + int(m.group(2))
    merchant = None
    m2 = re.search(r"([a-zA-Z]+)", filename)
    if m2:
        merchant = m2.group(1).capitalize()
    return {"merchant": merchant, "total_cents": amt}
