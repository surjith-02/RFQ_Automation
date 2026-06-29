import os
import logging
from logging.handlers import RotatingFileHandler

# Resolve log directory dynamically
STORAGE_BASE = "/storage" if os.path.exists("/storage") else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "storage"))
LOGS_DIR = os.path.join(STORAGE_BASE, "logs")
os.makedirs(LOGS_DIR, exist_ok=True)

def setup_logging(app_name: str = "rfq_app"):
    """
    Sets up a root logger with a console stream handler and a rotating file handler 
    pointing to storage/logs/app.log.
    """
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    formatter = logging.Formatter(log_format)
    
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    
    # Check if handlers are already configured to prevent duplicate outputs
    if not root_logger.handlers:
        # 1. Console Stream Handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)
        
        # 2. Rotating File Handler
        log_file_path = os.path.join(LOGS_DIR, "app.log")
        try:
            file_handler = RotatingFileHandler(
                log_file_path,
                maxBytes=5 * 1024 * 1024,  # 5MB per log file
                backupCount=5,              # Keep up to 5 backups
                encoding="utf-8"
            )
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except Exception as e:
            # Fallback if file writing is blocked/denied
            logging.error(f"Failed to initialize rotating file logger at {log_file_path}: {e}")
            
    logging.getLogger("logging_config").info("Logging system configured successfully.")
