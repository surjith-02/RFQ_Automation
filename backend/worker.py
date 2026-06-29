import os
import time
import shutil
import subprocess
import logging
from datetime import datetime
from sqlalchemy import text
from database.connection import Base, engine, SessionLocal
from models.rfq import RFQ, Attachment, RFQItem
from services.email_service import check_and_import_emails
from services.parser_service import parse_document
from services.ai_service import extract_rfq_data
from services.part_finder import search_part, seed_parts_database
from utils.logging_config import setup_logging

# Initialize rotating log system for background worker
setup_logging("worker")
logger = logging.getLogger("worker")

POLL_INTERVAL_SECONDS = 60
BACKUP_INTERVAL_HOURS = int(os.getenv("BACKUP_INTERVAL_HOURS", "24"))
BACKUP_INTERVAL_SECONDS = BACKUP_INTERVAL_HOURS * 3600


def run_database_backup():
    """
    Safely executes database backup. Copies the SQLite database file if active, 
    or executes pg_dump for PostgreSQL utilizing non-interactive password environments.
    """
    logger.info("Initiating automated database backup task...")
    try:
        # Resolve backup directory
        STORAGE_BASE = "/storage" if os.path.exists("/storage") else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "storage"))
        BACKUPS_DIR = os.path.join(STORAGE_BASE, "logs", "backups")
        os.makedirs(BACKUPS_DIR, exist_ok=True)
        
        db_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres_secure_pass@db:5432/rfq_db")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if db_url.startswith("sqlite"):
            # SQLite File Copy Backup
            db_file = "test_rfq.db"  # Default test db file
            if "///" in db_url:
                db_file = db_url.split("///")[-1]
            
            if os.path.exists(db_file):
                backup_file = os.path.join(BACKUPS_DIR, f"backup_{timestamp}.db")
                shutil.copy2(db_file, backup_file)
                logger.info(f"SQLite database backup written to: {backup_file}")
            else:
                logger.warning(f"SQLite file '{db_file}' not found on disk. Skipping backup.")
        else:
            # PostgreSQL pg_dump Backup
            pg_host = os.getenv("POSTGRES_HOST", "db")
            pg_user = os.getenv("POSTGRES_USER", "postgres")
            pg_db = os.getenv("POSTGRES_DB", "rfq_db")
            pg_pass = os.getenv("POSTGRES_PASSWORD", "postgres_secure_pass")
            
            backup_file = os.path.join(BACKUPS_DIR, f"backup_{timestamp}.sql")
            
            # Pass PG password in environment variable context for non-interactive dump
            env_context = os.environ.copy()
            env_context["PGPASSWORD"] = pg_pass
            
            cmd = ["pg_dump", "-h", pg_host, "-U", pg_user, "-d", pg_db, "-f", backup_file]
            
            logger.info(f"Running pg_dump command targeting Postgres host '{pg_host}'...")
            res = subprocess.run(cmd, env=env_context, capture_output=True, text=True)
            if res.returncode == 0:
                logger.info(f"PostgreSQL database backup written to: {backup_file}")
            else:
                logger.error(f"pg_dump execution failed (exit code {res.returncode}). Error: {res.stderr}")
                
    except Exception as e:
        logger.error(f"Database backup exception encountered: {e}", exc_info=True)


def process_pending_rfqs():
    """
    Looks for pending RFQ entries in the database, extracts text from 
    its body and attachments, sends it to the LLM, matches line items 
    to the inventory database, and stores the results.
    """
    db = SessionLocal()
    try:
        # Fetch all pending RFQs
        pending_rfqs = db.query(RFQ).filter(RFQ.status == "pending").all()
        if not pending_rfqs:
            return

        logger.info(f"Found {len(pending_rfqs)} pending RFQs for AI processing.")
        
        for rfq in pending_rfqs:
            logger.info(f"Starting AI extraction pipeline for RFQ ID={rfq.id} (Subject: {rfq.subject})...")
            
            # Set status to extracting to lock it
            rfq.status = "extracting"
            db.commit()
            
            try:
                # 1. Parse and extract text from email body and all attachments
                text_parts = [f"--- Email Body ---\n{rfq.body or ''}"]
                for att in rfq.attachments:
                    logger.info(f"Parsing attachment: {att.filename} at {att.file_path}")
                    att_text = parse_document(att.file_path)
                    text_parts.append(f"--- Attachment: {att.filename} ---\n{att_text}")
                
                full_text = "\n\n".join(text_parts)
                
                # 2. Call AI extraction service
                extraction = extract_rfq_data(full_text)
                if extraction:
                    # 3. Store extracted metadata
                    rfq.rfq_reference = extraction.rfq_reference
                    rfq.vessel_name = extraction.vessel_name
                    rfq.imo_number = extraction.imo_number
                    rfq.delivery_port = extraction.delivery_port
                    rfq.deadline = extraction.deadline
                    
                    # 4. Store extracted line items and find inventory matches
                    for item in extraction.items:
                        # Call PartFinder search to match item to inventory
                        matched_part, match_type, match_score = search_part(db, item.part_number, item.description)
                        
                        db_item = RFQItem(
                            rfq_id=rfq.id,
                            line_number=item.line_number,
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
                    
                    rfq.status = "extracted"
                    logger.info(f"Successfully processed RFQ ID={rfq.id}. Extracted {len(extraction.items)} items with matching complete.")
                else:
                    # Revert to pending if key is missing, or mark failed
                    api_key = os.getenv("GEMINI_API_KEY")
                    if not api_key or api_key == "your_gemini_api_key_here":
                        rfq.status = "pending"
                        logger.warning(f"AI extraction skipped (no API key). Reverted RFQ ID={rfq.id} to pending.")
                    else:
                        rfq.status = "failed"
                        logger.error(f"AI extraction failed to return data. Set RFQ ID={rfq.id} to failed.")
                
                db.commit()
                
            except Exception as e:
                db.rollback()
                logger.error(f"Failed to process RFQ ID={rfq.id}: {e}", exc_info=True)
                rfq.status = "failed"
                db.commit()
                
    except Exception as e:
        logger.error(f"Error checking pending RFQs: {e}", exc_info=True)
    finally:
        db.close()


def main():
    logger.info("RFQ Automation Background Worker starting...")
    
    # Auto-initialize database tables if they do not exist
    try:
        logger.info("Initializing database schema...")
        
        # 1. Enable pgvector extension if we are in PostgreSQL
        db = SessionLocal()
        try:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            db.commit()
            logger.info("pgvector extension enabled.")
        except Exception as ve:
            logger.warning(f"Could not enable pgvector extension (expected if using SQLite): {ve}")
        finally:
            db.close()
            
        # 2. Run DDL migration to create tables
        Base.metadata.create_all(bind=engine)
        logger.info("Database schema initialized successfully.")
        
        # 3. Seed inventory database with mock parts
        db = SessionLocal()
        try:
            seed_parts_database(db)
        finally:
            db.close()
            
    except Exception as e:
        logger.error(f"Failed to initialize database tables: {e}", exc_info=True)
    
    last_backup_time = time.time()
    
    # Run initial database backup on boot to confirm permissions
    run_database_backup()
    
    logger.info(f"Worker active. Polling mailbox and processing RFQs every {POLL_INTERVAL_SECONDS} seconds.")
    try:
        while True:
            current_time = time.time()
            
            # Check backup schedule
            if current_time - last_backup_time >= BACKUP_INTERVAL_SECONDS:
                run_database_backup()
                last_backup_time = current_time
                
            # 1. Fetch new emails
            logger.info("Executing periodic email intake scan...")
            try:
                imported_count = check_and_import_emails()
                if imported_count > 0:
                    logger.info(f"Successfully processed {imported_count} new RFQ email(s).")
                else:
                    logger.info("Scan complete. No new RFQ emails found.")
            except Exception as e:
                logger.error(f"Error occurred during email intake scan: {e}")
                
            # 2. Process any pending RFQs through parser and AI services
            try:
                process_pending_rfqs()
            except Exception as e:
                logger.error(f"Error occurred during AI extraction processing: {e}")
                
            time.sleep(POLL_INTERVAL_SECONDS)
    except KeyboardInterrupt:
        logger.info("Worker shutdown requested by user. Exiting...")

if __name__ == "__main__":
    main()
