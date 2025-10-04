import uuid
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from .db import Base

class Home(Base):
    __tablename__ = "homes"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    clients = relationship("Client", back_populates="home")

class Client(Base):
    __tablename__ = "clients"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    home_id = Column(String, ForeignKey("homes.id"), nullable=False)
    internal_code = Column(String, unique=True, nullable=False)
    display_name = Column(String, nullable=True)
    home = relationship("Home", back_populates="clients")

class Receipt(Base):
    __tablename__ = "receipts"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id = Column(String, ForeignKey("clients.id"), nullable=False)
    ts = Column(DateTime, default=datetime.utcnow)
    merchant = Column(String, nullable=True)
    total_cents = Column(Integer, nullable=True)
    tax_cents = Column(Integer, nullable=True)
    image_path = Column(Text, nullable=True)
    ocr_json = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="NEW")

class RegisterEntry(Base):
    __tablename__ = "register_entries"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id = Column(String, ForeignKey("clients.id"), nullable=False)
    ts = Column(DateTime, default=datetime.utcnow)
    merchant = Column(String, nullable=True)
    amount_cents = Column(Integer, nullable=False)
    source = Column(String, nullable=False, default="OCR")  # or MANUAL
