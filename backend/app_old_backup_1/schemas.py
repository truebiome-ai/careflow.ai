from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class ReceiptCreate(BaseModel):
    client_id: str
    ts: Optional[datetime]
    merchant: Optional[str]
    total_cents: Optional[int]

class ReceiptOut(BaseModel):
    id: str
    client_id: str
    ts: datetime
    merchant: Optional[str]
    total_cents: Optional[int]
    status: str
    class Config:
        orm_mode = True

class RegisterEntryCreate(BaseModel):
    client_id: str
    ts: datetime
    merchant: str
    amount_cents: int

class RegisterEntryOut(BaseModel):
    id: str
    client_id: str
    ts: datetime
    merchant: str
    amount_cents: int
    source: str
    class Config:
        orm_mode = True
