from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float
from sqlalchemy.orm import relationship
from datetime import datetime
from pgvector.sqlalchemy import Vector
from database.connection import Base

class RFQ(Base):
    __tablename__ = "rfqs"

    id = Column(Integer, primary_key=True, index=True)
    email_message_id = Column(String, unique=True, index=True, nullable=True)
    sender = Column(String, nullable=False)
    subject = Column(String, nullable=False)
    body = Column(Text, nullable=True)
    received_at = Column(DateTime, nullable=False)
    status = Column(String, default="pending")  # pending, extracting, extracted, failed
    created_at = Column(DateTime, default=datetime.utcnow)

    # Extracted metadata
    rfq_reference = Column(String, nullable=True)
    vessel_name = Column(String, nullable=True)
    imo_number = Column(String, nullable=True)
    delivery_port = Column(String, nullable=True)
    deadline = Column(String, nullable=True)

    attachments = relationship("Attachment", back_populates="rfq", cascade="all, delete-orphan")
    items = relationship("RFQItem", back_populates="rfq", cascade="all, delete-orphan")
    quotations = relationship("Quotation", back_populates="rfq", cascade="all, delete-orphan")


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    rfq_id = Column(Integer, ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_size = Column(Integer, nullable=True)
    content_type = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    rfq = relationship("RFQ", back_populates="attachments")


class RFQItem(Base):
    __tablename__ = "rfq_items"

    id = Column(Integer, primary_key=True, index=True)
    rfq_id = Column(Integer, ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False)
    line_number = Column(Integer, nullable=True)
    part_number = Column(String, nullable=True)
    description = Column(Text, nullable=False)
    quantity = Column(Float, nullable=False)
    unit = Column(String, nullable=True)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # PartFinder mapping fields
    matched_part_id = Column(Integer, ForeignKey("parts.id", ondelete="SET NULL"), nullable=True)
    match_type = Column(String, nullable=True)  # exact, semantic, none
    match_score = Column(Float, nullable=True)

    rfq = relationship("RFQ", back_populates="items")
    matched_part = relationship("Part")


class Part(Base):
    __tablename__ = "parts"

    id = Column(Integer, primary_key=True, index=True)
    part_number = Column(String, index=True, nullable=False)
    description = Column(Text, nullable=False)
    price = Column(Float, nullable=False)
    supplier = Column(String, nullable=True)
    embedding = Column(Vector(768), nullable=True) # 768 dimensions for Gemini text-embedding-004
    created_at = Column(DateTime, default=datetime.utcnow)


class Quotation(Base):
    __tablename__ = "quotations"

    id = Column(Integer, primary_key=True, index=True)
    rfq_id = Column(Integer, ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False)
    quote_number = Column(String, unique=True, index=True, nullable=False)
    total_amount = Column(Float, nullable=False)
    status = Column(String, default="draft")  # draft, awaiting_approval, approved, sent, rejected
    pdf_path = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    rfq = relationship("RFQ", back_populates="quotations")
