import os
import logging
from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from models.rfq import RFQ, RFQItem, Quotation

logger = logging.getLogger("quote_service")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Storage setup
STORAGE_BASE = "/storage" if os.path.exists("/storage") else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "storage"))
QUOTES_DIR = os.path.join(STORAGE_BASE, "quotations")
os.makedirs(QUOTES_DIR, exist_ok=True)

def generate_quote_number(db: Session) -> str:
    """Generates a unique quote number (e.g. Q-2026-0001) based on current year and count."""
    year = datetime.now().year
    prefix = f"Q-{year}-"
    
    # Count quotes matching current year
    count = db.query(Quotation).filter(Quotation.quote_number.like(f"{prefix}%")).count()
    return f"{prefix}{count + 1:04d}"


def render_quote_pdf(rfq: RFQ, quote_number: str, items: List[RFQItem], total_amount: float, pdf_path: str):
    """Generates a professional quote sheet PDF using ReportLab layout structures."""
    logger.info(f"Rendering quotation PDF to: {pdf_path}")
    doc = SimpleDocTemplate(
        pdf_path, 
        pagesize=letter, 
        rightMargin=40, 
        leftMargin=40, 
        topMargin=40, 
        bottomMargin=40
    )
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    company_style = ParagraphStyle(
        'CompanyTitle',
        parent=styles['Normal'],
        fontSize=16,
        leading=20,
        textColor=colors.HexColor("#1A365D"),
        fontName="Helvetica-Bold"
    )
    
    doc_title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#2B6CB0"),
        fontName="Helvetica-Bold",
        alignment=2  # Right-aligned
    )
    
    label_style = ParagraphStyle(
        'HeaderLabel',
        parent=styles['Normal'],
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#4A5568"),
        fontName="Helvetica-Bold"
    )
    
    val_style = ParagraphStyle(
        'HeaderValue',
        parent=styles['Normal'],
        fontSize=9,
        leading=11,
        textColor=colors.black,
        fontName="Helvetica"
    )
    
    th_style = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontSize=8,
        leading=10,
        textColor=colors.white,
        fontName="Helvetica-Bold"
    )
    
    td_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontSize=8,
        leading=10,
        textColor=colors.black,
        fontName="Helvetica"
    )
    
    # 1. Document Header Block (2-column layout)
    header_data = [
        [
            Paragraph("ANTIGRAVITY MARINE SUPPLIES", company_style),
            Paragraph("QUOTATION", doc_title_style)
        ],
        [
            Paragraph("100 Ocean Drive, Marine Zone<br/>Email: sales@antigravitymarine.com", styles['Normal']),
            Paragraph(f"Quote Number: {quote_number}<br/>Date: {datetime.now().strftime('%Y-%m-%d')}", styles['Normal'])
        ]
    ]
    header_table = Table(header_data, colWidths=[260, 260])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 15))
    
    # 2. RFQ Info Block
    rfq_data = [
        [
            Paragraph("Vessel Name:", label_style),
            Paragraph(rfq.vessel_name or "N/A", val_style),
            Paragraph("Delivery Port:", label_style),
            Paragraph(rfq.delivery_port or "N/A", val_style),
        ],
        [
            Paragraph("RFQ Reference:", label_style),
            Paragraph(rfq.rfq_reference or "N/A", val_style),
            Paragraph("Inquiry Date:", label_style),
            Paragraph(rfq.received_at.strftime('%Y-%m-%d') if rfq.received_at else "N/A", val_style),
        ]
    ]
    rfq_table = Table(rfq_data, colWidths=[90, 170, 90, 170])
    rfq_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#F7FAFC")),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 6),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor("#E2E8F0")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#EDF2F7")),
    ]))
    story.append(rfq_table)
    story.append(Spacer(1, 20))
    
    # 3. Line Items Grid
    table_data = [[
        Paragraph("Line", th_style),
        Paragraph("Part Number", th_style),
        Paragraph("Description", th_style),
        Paragraph("Qty", th_style),
        Paragraph("Unit", th_style),
        Paragraph("Unit Price", th_style),
        Paragraph("Total (USD)", th_style),
    ]]
    
    for item in items:
        # Fetch price from matched Part model
        unit_price = item.matched_part.price if item.matched_part else 0.0
        line_total = unit_price * item.quantity
        
        table_data.append([
            Paragraph(str(item.line_number or ""), td_style),
            Paragraph(item.part_number or "N/A", td_style),
            Paragraph(item.description, td_style),
            Paragraph(str(item.quantity), td_style),
            Paragraph(item.unit or "PCS", td_style),
            Paragraph(f"${unit_price:.2f}", td_style),
            Paragraph(f"${line_total:.2f}", td_style),
        ])
        
    # Totals Row
    table_data.append([
        "", "", "", "", "",
        Paragraph("Grand Total (USD):", label_style),
        Paragraph(f"${total_amount:.2f}", label_style)
    ])
    
    # Column Widths (Must sum to 520)
    col_widths = [30, 85, 215, 35, 35, 60, 60]
    items_table = Table(table_data, colWidths=col_widths)
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#2B6CB0")),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,0), 6),
        ('TOPPADDING', (0,0), (-1,0), 6),
        ('PADDING', (0,1), (-1,-1), 5),
        ('GRID', (0,0), (-1,-2), 0.5, colors.HexColor("#CBD5E0")),
        ('LINEBELOW', (0,-1), (-1,-1), 1.5, colors.HexColor("#2B6CB0")),
        ('SPAN', (0,-1), (4,-1)),
        ('BACKGROUND', (5,-1), (-1,-1), colors.HexColor("#EDF2F7")),
        ('BOX', (5,-1), (-1,-1), 0.5, colors.HexColor("#CBD5E0")),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 30))
    
    # 4. Footer Block
    story.append(Paragraph("<b>Terms & Conditions:</b>", styles['Normal']))
    story.append(Paragraph("1. Prices are valid for 30 days from quotation date.", styles['Normal']))
    story.append(Paragraph("2. Payment terms: Net 30 days.", styles['Normal']))
    story.append(Paragraph("3. Delivery: Subject to stock availability.", styles['Normal']))
    
    doc.build(story)


def create_quotation(db: Session, rfq_id: int) -> Optional[Quotation]:
    """Calculates pricing, assigns a quotation number, generates the PDF sheet, and stores metadata in DB."""
    logger.info(f"Creating quotation for RFQ ID={rfq_id}...")
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        logger.error(f"RFQ ID={rfq_id} not found. Cannot generate quotation.")
        return None

    # Load line items
    items = rfq.items
    if not items:
        logger.warning(f"RFQ ID={rfq_id} has no line items. Cannot generate quotation.")
        return None

    # Calculate total pricing
    total_amount = 0.0
    for item in items:
        unit_price = item.matched_part.price if item.matched_part else 0.0
        total_amount += unit_price * item.quantity

    # Generate details
    quote_number = generate_quote_number(db)
    pdf_filename = f"{quote_number}.pdf"
    pdf_path = os.path.join(QUOTES_DIR, pdf_filename)

    try:
        # Render PDF document to disk
        render_quote_pdf(rfq, quote_number, items, total_amount, pdf_path)
        
        # Save record to database
        quote = Quotation(
            rfq_id=rfq.id,
            quote_number=quote_number,
            total_amount=total_amount,
            pdf_path=pdf_path,
            status="draft"
        )
        db.add(quote)
        db.commit()
        
        logger.info(f"Successfully created Quotation ID={quote.id} (Quote Number={quote_number})")
        return quote
        
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create quotation for RFQ ID={rfq_id}: {e}", exc_info=True)
        return None


def update_quote_status(db: Session, quote_id: int, new_status: str) -> Optional[Quotation]:
    """Updates quote status (approval workflow). Valid statuses: draft, awaiting_approval, approved, sent, rejected."""
    quote = db.query(Quotation).filter(Quotation.id == quote_id).first()
    if not quote:
        logger.error(f"Quotation ID={quote_id} not found.")
        return None

    valid_statuses = ["draft", "awaiting_approval", "approved", "sent", "rejected"]
    if new_status not in valid_statuses:
        raise ValueError(f"Invalid status '{new_status}'. Supported options are: {valid_statuses}")

    quote.status = new_status
    db.commit()
    logger.info(f"Updated Quotation ID={quote_id} status to '{new_status}'")
    return quote
