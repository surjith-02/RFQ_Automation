import os
import logging
from PIL import Image

logger = logging.getLogger("parser_service")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

def extract_text_from_pdf_ocr(file_path: str) -> str:
    """Converts PDF pages to images and runs Tesseract OCR on them."""
    try:
        from pdf2image import convert_from_path
        import pytesseract
        
        logger.info(f"Running OCR on scanned PDF: {file_path}")
        images = convert_from_path(file_path)
        ocr_text = []
        for i, image in enumerate(images):
            logger.info(f"OCR processing page {i+1}/{len(images)}...")
            page_text = pytesseract.image_to_string(image)
            ocr_text.append(f"--- Page {i+1} ---")
            ocr_text.append(page_text)
        return "\n".join(ocr_text)
    except Exception as e:
        logger.error(f"OCR failed for PDF {file_path}: {e}")
        return f"[Error: OCR failed. Verify tesseract-ocr and poppler-utils are installed. {e}]"


def extract_text_from_pdf(file_path: str) -> str:
    """Attempts standard text extraction from a PDF; falls back to OCR if scanned."""
    import pdfplumber
    text_content = []
    
    try:
        with pdfplumber.open(file_path) as pdf:
            for i, page in enumerate(pdf.pages):
                page_text = page.extract_text()
                if page_text:
                    text_content.append(page_text)
                
                # Try table extraction
                tables = page.extract_tables()
                if tables:
                    for table in tables:
                        text_content.append("--- Table Start ---")
                        for row in table:
                            # Format cells as tab-separated values
                            row_str = "\t".join([str(cell).strip() if cell is not None else "" for cell in row])
                            if row_str.strip():
                                text_content.append(row_str)
                        text_content.append("--- Table End ---")
    except Exception as e:
        logger.error(f"Error parsing PDF {file_path}: {e}")
        
    full_text = "\n".join(text_content).strip()
    
    # If PDF contains very little text (e.g. less than 50 characters), fall back to OCR
    if len(full_text) < 50:
        logger.info(f"Extracted only {len(full_text)} characters from PDF text layer. Falling back to OCR.")
        return extract_text_from_pdf_ocr(file_path)
        
    return full_text


def extract_text_from_excel(file_path: str) -> str:
    """Extracts text row-by-row from all sheets in an Excel workbook."""
    from openpyxl import load_workbook
    
    try:
        wb = load_workbook(file_path, data_only=True, read_only=True)
        sheets_text = []
        for sheet_name in wb.sheetnames:
            sheet = wb[sheet_name]
            sheets_text.append(f"--- Sheet: {sheet_name} ---")
            for row in sheet.iter_rows(values_only=True):
                # Map cell values to strings, replacing None with empty space
                row_str = "\t".join([str(val).strip() if val is not None else "" for val in row])
                if row_str.strip():
                    sheets_text.append(row_str)
        wb.close()
        return "\n".join(sheets_text)
    except Exception as e:
        logger.error(f"Error parsing Excel {file_path}: {e}")
        return f"[Error: Excel parsing failed. {e}]"


def extract_text_from_word(file_path: str) -> str:
    """Extracts text paragraphs and tables from a Word (.docx) document."""
    import docx
    
    try:
        doc = docx.Document(file_path)
        full_text = []
        
        # Parse paragraphs
        for para in doc.paragraphs:
            if para.text.strip():
                full_text.append(para.text)
                
        # Parse tables
        for table in doc.tables:
            full_text.append("--- Table Start ---")
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells]
                # Filter out adjacent duplicates (which happen when cells are merged)
                clean_row = []
                for val in row_text:
                    if not clean_row or clean_row[-1] != val:
                        clean_row.append(val)
                full_text.append("\t".join(clean_row))
            full_text.append("--- Table End ---")
            
        return "\n".join(full_text)
    except Exception as e:
        logger.error(f"Error parsing Word document {file_path}: {e}")
        return f"[Error: Word parsing failed. {e}]"


def extract_text_from_image(file_path: str) -> str:
    """Extracts text from an image utilizing Tesseract OCR."""
    import pytesseract
    
    try:
        logger.info(f"Running OCR on image: {file_path}")
        img = Image.open(file_path)
        return pytesseract.image_to_string(img)
    except Exception as e:
        logger.error(f"OCR failed for image {file_path}: {e}")
        return f"[Error: Image OCR failed. Verify tesseract-ocr is installed. {e}]"


def parse_document(file_path: str) -> str:
    """
    Main entry point for document parsing. Identifies the file type by extension 
    and routes it to the corresponding extractor.
    """
    if not os.path.exists(file_path):
        return f"[Error: File not found at {file_path}]"
        
    _, ext = os.path.splitext(file_path.lower())
    
    logger.info(f"Routing file {file_path} (extension: {ext}) to parser...")
    
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    elif ext in [".xlsx", ".xls"]:
        return extract_text_from_excel(file_path)
    elif ext in [".docx", ".doc"]:
        return extract_text_from_word(file_path)
    elif ext in [".png", ".jpg", ".jpeg", ".tiff", ".bmp"]:
        return extract_text_from_image(file_path)
    elif ext in [".txt", ".csv"]:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception as e:
            return f"[Error: Text file read failed. {e}]"
    else:
        return f"[Error: Unsupported file format '{ext}']"
