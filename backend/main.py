import os
from typing import List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, Depends, HTTPException, status, Security
from fastapi.security import APIKeyHeader, APIKeyQuery
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database.connection import get_db
from models.rfq import RFQ, RFQItem, Quotation, Part
from services.quote_service import create_quotation, update_quote_status
from services.part_finder import search_part
from utils.logging_config import setup_logging

# Initialize rotating log system
setup_logging("api")

app = FastAPI(
    title="RFQ Automation API",
    description="Backend API for managing RFQs and Quotation Workflows with Production Security",
    version="0.3.0"
)

# Configure CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Authentication Configuration ---
API_KEY_HEADER = APIKeyHeader(name="X-API-KEY", auto_error=False)
API_KEY_QUERY = APIKeyQuery(name="api_key", auto_error=False)
SECRET_API_KEY = os.getenv("SECRET_API_KEY", "rfq_auth_secret_key")

def get_api_key(
    header_key: Optional[str] = Security(API_KEY_HEADER),
    query_key: Optional[str] = Security(API_KEY_QUERY)
) -> str:
    """
    Security dependency protecting endpoints. 
    Accepts keys in headers or query parameters (required for direct PDF download tabs).
    """
    key = header_key or query_key
    if not key or key != SECRET_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing API key."
        )
    return key

# --- Pydantic Validation Schemas ---
class RFQUpdate(BaseModel):
    rfq_reference: Optional[str] = None
    vessel_name: Optional[str] = None
    imo_number: Optional[str] = None
    delivery_port: Optional[str] = None
    deadline: Optional[str] = None
    status: Optional[str] = None

class ItemUpdate(BaseModel):
    id: Optional[int] = None
    line_number: Optional[int] = None
    part_number: Optional[str] = None
    description: str
    quantity: float
    unit: Optional[str] = None
    comments: Optional[str] = None

class StatusUpdate(BaseModel):
    status: str

# --- Endpoints ---

@app.get("/")
def read_root():
    return {"message": "RFQ Automation API is running"}


@app.get("/api/rfqs", dependencies=[Depends(get_api_key)])
def get_rfqs(db: Session = Depends(get_db)):
    """Fetch lists of all RFQs with basic metadata and attachment counts."""
    rfqs = db.query(RFQ).order_by(RFQ.created_at.desc()).all()
    result = []
    for r in rfqs:
        result.append({
            "id": r.id,
            "sender": r.sender,
            "subject": r.subject,
            "received_at": r.received_at,
            "status": r.status,
            "vessel_name": r.vessel_name,
            "rfq_reference": r.rfq_reference,
            "attachment_count": len(r.attachments),
            "item_count": len(r.items)
        })
    return result


@app.get("/api/rfqs/{rfq_id}", dependencies=[Depends(get_api_key)])
def get_rfq_detail(rfq_id: int, db: Session = Depends(get_db)):
    """Fetch all details for a single RFQ, including items and associated quotes."""
    r = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="RFQ not found")
        
    return {
        "id": r.id,
        "sender": r.sender,
        "subject": r.subject,
        "body": r.body,
        "received_at": r.received_at,
        "status": r.status,
        "vessel_name": r.vessel_name,
        "imo_number": r.imo_number,
        "delivery_port": r.delivery_port,
        "deadline": r.deadline,
        "rfq_reference": r.rfq_reference,
        "attachments": [{"id": a.id, "filename": a.filename, "file_size": a.file_size} for a in r.attachments],
        "items": [{
            "id": i.id,
            "line_number": i.line_number,
            "part_number": i.part_number,
            "description": i.description,
            "quantity": i.quantity,
            "unit": i.unit,
            "comments": i.comments,
            "matched_part_id": i.matched_part_id,
            "match_type": i.match_type,
            "match_score": i.match_score,
            "price": i.matched_part.price if i.matched_part else None,
            "supplier": i.matched_part.supplier if i.matched_part else None
        } for i in r.items],
        "quotations": [{
            "id": q.id,
            "quote_number": q.quote_number,
            "total_amount": q.total_amount,
            "status": q.status,
            "created_at": q.created_at
        } for q in r.quotations]
    }


@app.put("/api/rfqs/{rfq_id}", dependencies=[Depends(get_api_key)])
def update_rfq_metadata(rfq_id: int, data: RFQUpdate, db: Session = Depends(get_db)):
    """Update RFQ header metadata fields."""
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")
        
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(rfq, key, value)
        
    db.commit()
    db.refresh(rfq)
    return {"message": "RFQ metadata updated successfully"}


@app.put("/api/rfqs/{rfq_id}/items", dependencies=[Depends(get_api_key)])
def update_rfq_items(rfq_id: int, items_data: List[ItemUpdate], db: Session = Depends(get_db)):
    """
    Overwrites the line items list for an RFQ, re-triggers PartFinder matching 
    for modified descriptions, and persists the items.
    """
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")

    # Clear existing items
    db.query(RFQItem).filter(RFQItem.rfq_id == rfq_id).delete()

    # Re-insert updated items and run mapping searches
    for idx, item in enumerate(items_data):
        matched_part, match_type, match_score = search_part(db, item.part_number, item.description)
        
        db_item = RFQItem(
            rfq_id=rfq_id,
            line_number=item.line_number or (idx + 1),
            part_number=item.part_number,
            description=item.description,
            quantity=item.quantity,
            unit=item.unit,
            comments=item.comments,
            matched_part_id=matched_part.id if matched_part else None,
            match_type=match_type,
            match_score=match_score
        )
        db.add(db_item)
        
    db.commit()
    return {"message": "RFQ items updated and re-matched successfully"}


@app.post("/api/rfqs/{rfq_id}/quote", dependencies=[Depends(get_api_key)])
def generate_rfq_quote(rfq_id: int, db: Session = Depends(get_db)):
    """Triggers Quotation PDF compiler and saves quote record to DB."""
    quote = create_quotation(db, rfq_id)
    if not quote:
        raise HTTPException(
            status_code=400, 
            detail="Failed to generate quotation. Check if RFQ contains matched items."
        )
    return {
        "id": quote.id,
        "quote_number": quote.quote_number,
        "total_amount": quote.total_amount,
        "status": quote.status
    }


@app.post("/api/quotes/{quote_id}/status", dependencies=[Depends(get_api_key)])
def change_quote_status(quote_id: int, payload: StatusUpdate, db: Session = Depends(get_db)):
    """Transitions quote approval status (draft, awaiting_approval, approved, sent, rejected)."""
    try:
        quote = update_quote_status(db, quote_id, payload.status)
        if not quote:
            raise HTTPException(status_code=404, detail="Quotation not found")
        return {"status": quote.status, "message": "Quotation status updated successfully"}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.get("/api/quotes/{quote_id}/pdf", dependencies=[Depends(get_api_key)])
def download_quote_pdf(quote_id: int, db: Session = Depends(get_db)):
    """Stream download for generated quote PDF sheets."""
    quote = db.query(Quotation).filter(Quotation.id == quote_id).first()
    if not quote:
        raise HTTPException(status_code=404, detail="Quotation not found")
        
    if not os.path.exists(quote.pdf_path):
        raise HTTPException(status_code=404, detail="PDF quotation file not found on disk")
        
    return FileResponse(
        quote.pdf_path, 
        media_type="application/pdf", 
        filename=os.path.basename(quote.pdf_path)
    )
