import os
import logging
import json
from typing import List, Optional
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger("ai_service")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Define Pydantic response schemas for structured extraction
class RFQItemSchema(BaseModel):
    line_number: Optional[int] = Field(None, description="Line number of the item if available")
    part_number: Optional[str] = Field(None, description="Part number, model number, drawing number, or catalog reference")
    description: str = Field(..., description="Detailed description of the requested part")
    quantity: float = Field(..., description="Quantity requested")
    unit: Optional[str] = Field(None, description="Unit of measurement (e.g. PCS, SET, MTRS)")
    comments: Optional[str] = Field(None, description="Additional notes or specifications for this line item")

class RFQExtractionSchema(BaseModel):
    rfq_reference: Optional[str] = Field(None, description="Reference number of the RFQ")
    vessel_name: Optional[str] = Field(None, description="Vessel / ship name if mentioned")
    imo_number: Optional[str] = Field(None, description="IMO number of the vessel (7 digits)")
    delivery_port: Optional[str] = Field(None, description="Requested port of delivery")
    deadline: Optional[str] = Field(None, description="Quotation deadline date")
    items: List[RFQItemSchema] = Field(default=[], description="List of individual items extracted from the RFQ")

# Load configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
def _generate_structured_content(client: genai.Client, model: str, system_instruction: str, text_content: str):
    """Retries Gemini structured content generation call on API network/limit failures."""
    logger.info("Executing Gemini content generation API call...")
    return client.models.generate_content(
        model=model,
        contents=f"Please extract all items and metadata from the following text:\n\n{text_content}",
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=RFQExtractionSchema,
            temperature=0.0
        )
    )

def extract_rfq_data(text_content: str) -> Optional[RFQExtractionSchema]:
    """
    Sends the extracted RFQ text to the Gemini API, 
    enforcing a structured Pydantic response schema.
    """
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        logger.warning("GEMINI_API_KEY is not configured or is using default placeholder. Skipping AI extraction.")
        return None

    logger.info(f"Initiating AI extraction using model: {GEMINI_MODEL}...")
    try:
        # Initialize Google GenAI client
        client = genai.Client(api_key=GEMINI_API_KEY)
        
        system_instruction = (
            "You are a maritime procurement expert. Your task is to analyze raw text extracted from "
            "RFQ emails and attachments (PDFs, spreadsheets, word documents) and extract the key "
            "metadata and line items. Provide clean, well-structured data. "
            "For items, separate the part number if it is embedded in the description. "
            "Estimate standard units if unclear (e.g., PCS, SET). Make sure numbers are floats."
        )

        response = _generate_structured_content(client, GEMINI_MODEL, system_instruction, text_content)
        
        # Parse output text into Pydantic schema
        result_json = json.loads(response.text)
        logger.info(f"AI extraction completed successfully. Extracted {len(result_json.get('items', []))} items.")
        return RFQExtractionSchema(**result_json)
        
    except Exception as e:
        logger.error(f"Error during Gemini AI content generation: {e}", exc_info=True)
        return None
