import os
import uuid
import logging
from datetime import datetime
from imap_tools import MailBox, AND
from database.connection import SessionLocal
from models.rfq import RFQ, Attachment
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger("email_service")
logging.basicConfig(level=logging.INFO)

# Storage configuration
STORAGE_BASE = "/storage" if os.path.exists("/storage") else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "storage"))
RFQS_DIR = os.path.join(STORAGE_BASE, "rfqs")
os.makedirs(RFQS_DIR, exist_ok=True)

# IMAP credentials from environment
IMAP_SERVER = os.getenv("IMAP_SERVER", "imap.example.com")
IMAP_PORT = os.getenv("IMAP_PORT", "993")
IMAP_USERNAME = os.getenv("IMAP_USERNAME", "rfq@example.com")
IMAP_PASSWORD = os.getenv("IMAP_PASSWORD", "your_secure_password")
IMAP_FOLDER = os.getenv("IMAP_FOLDER", "INBOX")

# Subject keywords to filter for RFQs
RFQ_KEYWORDS = ["rfq", "request for quote", "quotation", "inquiry", "quote request"]

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
def _connect_and_login(mailbox: MailBox, username: str, password: str, folder: str):
    """Retries IMAP mailbox login block on connection/login failure."""
    logger.info("Attempting IMAP login verification...")
    mailbox.login(username, password, initial_folder=folder)

def check_and_import_emails() -> int:
    """
    Connects to the mailbox, fetches unread RFQ emails, 
    stores attachments, and writes metadata to the database.
    """
    # Check if credentials are placeholders or empty
    if IMAP_USERNAME == "rfq@example.com" or not IMAP_SERVER:
        logger.warning("IMAP credentials are at default placeholders. Skipping email check.")
        return 0

    logger.info(f"Connecting to IMAP server {IMAP_SERVER}:{IMAP_PORT} as {IMAP_USERNAME}...")
    
    count = 0
    db = SessionLocal()
    try:
        with MailBox(IMAP_SERVER, port=int(IMAP_PORT)) as mailbox:
            _connect_and_login(mailbox, IMAP_USERNAME, IMAP_PASSWORD, IMAP_FOLDER)
            logger.info("Successfully authenticated. Fetching unread emails...")
            
            # Fetch unread emails
            for msg in mailbox.fetch(AND(seen=False)):
                subject = msg.subject or ""
                subject_lower = subject.lower()
                
                # Filter emails by subject keywords
                if not any(kw in subject_lower for kw in RFQ_KEYWORDS):
                    logger.info(f"Skipping email UID {msg.uid}: Subject '{subject}' does not match RFQ keywords.")
                    continue
                
                logger.info(f"Processing RFQ email: UID={msg.uid}, Subject='{subject}', From='{msg.from_}'")
                
                # Check duplicate email using message ID
                existing = db.query(RFQ).filter(RFQ.email_message_id == msg.message_id).first()
                if existing:
                    logger.info(f"Email with message_id {msg.message_id} already processed. Marking seen.")
                    mailbox.see(msg.uid)
                    continue
                
                # Create RFQ Database Record
                # Convert timezone-aware datetime to naive UTC for simpler DB storage
                received_dt = msg.date
                if received_dt is not None:
                    received_dt = received_dt.replace(tzinfo=None)
                else:
                    received_dt = datetime.utcnow()

                rfq_record = RFQ(
                    email_message_id=msg.message_id,
                    sender=msg.from_,
                    subject=subject,
                    body=msg.text or msg.html or "",
                    received_at=received_dt,
                    status="pending"
                )
                db.add(rfq_record)
                db.flush() # Fetch generated ID
                
                # Download attachments
                has_attachments = False
                for att in msg.attachments:
                    # Skip attachments without filename
                    if not att.filename:
                        continue
                    
                    has_attachments = True
                    # Avoid collisions by prepending a short UUID
                    unique_filename = f"{uuid.uuid4().hex[:8]}_{att.filename}"
                    save_path = os.path.join(RFQS_DIR, unique_filename)
                    
                    logger.info(f"Saving attachment {att.filename} to {save_path} ({len(att.payload)} bytes)...")
                    with open(save_path, "wb") as f:
                        f.write(att.payload)
                    
                    # Create Attachment Database Record
                    db_att = Attachment(
                        rfq_id=rfq_record.id,
                        filename=att.filename,
                        file_path=save_path,
                        file_size=len(att.payload),
                        content_type=att.content_type
                    )
                    db.add(db_att)
                
                # Mark email as read
                mailbox.see(msg.uid)
                db.commit()
                count += 1
                logger.info(f"Completed processing RFQ email. Saved to DB: RFQ ID={rfq_record.id}, Has Attachments={has_attachments}")
                
    except Exception as e:
        db.rollback()
        logger.error(f"Error checking emails: {e}", exc_info=True)
    finally:
        db.close()
        
    return count
