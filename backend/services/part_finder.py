import os
import logging
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from google import genai
from models.rfq import Part

logger = logging.getLogger("part_finder")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Load configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

def get_embedding(text: str) -> Optional[List[float]]:
    """Calculates a 768-dimensional vector embedding for the input text using Gemini."""
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        logger.warning("GEMINI_API_KEY is not configured. Cannot generate embeddings.")
        return None
        
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.embed_content(
            model="text-embedding-004",
            contents=text
        )
        # Extract vector values
        if response.embeddings and len(response.embeddings) > 0:
            return response.embeddings[0].values
        return None
    except Exception as e:
        logger.error(f"Failed to generate embedding for text: {text[:30]}... Error: {e}")
        return None


def search_part(db: Session, part_number: Optional[str], description: str, similarity_threshold: float = 0.65) -> Tuple[Optional[Part], str, Optional[float]]:
    """
    Search for a matching part in the inventory.
    Routes matching:
    1. Try exact match on part_number (if provided).
    2. If not found or part_number is missing, calculate description embedding and perform pgvector cosine similarity search.
    """
    # 1. Exact Search (if part number is available)
    if part_number:
        clean_pn = part_number.strip()
        logger.info(f"Executing exact search for part number: {clean_pn}")
        exact_match = db.query(Part).filter(Part.part_number == clean_pn).first()
        if exact_match:
            logger.info(f"Exact match found: ID={exact_match.id}, Part Number={exact_match.part_number}")
            return exact_match, "exact", 1.0

    # 2. Semantic Search
    logger.info(f"Executing semantic search for description: '{description[:50]}...'")
    query_vector = get_embedding(description)
    if not query_vector:
        logger.warning("Embedding generation failed or skipped. Skipping semantic search.")
        return None, "none", None

    try:
        # Query closest part using cosine distance
        # Cosine distance = 1 - cosine similarity. 
        # A distance of 0 means identical, 1 means orthogonal (dissimilar), 2 means opposite.
        distance_expression = Part.embedding.cosine_distance(query_vector)
        match = db.query(Part, distance_expression.label("distance")).order_by("distance").first()
        
        if match:
            part, distance = match
            # Avoid None distance (e.g. if database entry has no embedding)
            if distance is not None:
                similarity = float(1.0 - distance)
                logger.info(f"Closest semantic candidate: ID={part.id}, Part={part.part_number}, Distance={distance:.4f}, Similarity={similarity:.4f}")
                if similarity >= similarity_threshold:
                    logger.info(f"Semantic match approved (Similarity {similarity:.4f} >= threshold {similarity_threshold})")
                    return part, "semantic", similarity
                else:
                    logger.info(f"Match rejected (Similarity {similarity:.4f} below threshold {similarity_threshold})")
            else:
                logger.warning(f"Matched part ID={part.id} has null vector embedding.")

    except Exception as e:
        logger.error(f"Semantic search query execution failed: {e}", exc_info=True)

    return None, "none", None


def seed_parts_database(db: Session):
    """Seeds the inventory parts table with mock parts and pre-calculates embeddings."""
    try:
        # Check if table already contains data
        count = db.query(Part).count()
        if count > 0:
            logger.info(f"Parts table already contains {count} parts. Skipping seeding.")
            return

        logger.info("Seeding inventory parts database...")
        mock_parts = [
            {
                "part_number": "BV-100-SS",
                "description": "Ball Valve 1 Inch Stainless Steel 1000 WOG Threaded Female NPT",
                "price": 45.0,
                "supplier": "FluidControl Corp"
            },
            {
                "part_number": "GT-200-CI",
                "description": "Gate Valve 2 Inch Cast Iron Flanged Class 125 Non-Rising Stem",
                "price": 120.0,
                "supplier": "MarineValves Inc"
            },
            {
                "part_number": "GK-DN100-NEO",
                "description": "Neoprene Rubber Flange Gasket DN100 PN16 Full Face 3mm thickness",
                "price": 8.50,
                "supplier": "SealsUnlimited"
            },
            {
                "part_number": "CP-50-BR",
                "description": "Centrifugal Pump 50 GPM Bronze Impeller 2 HP Class 125 NPT Inlet",
                "price": 850.0,
                "supplier": "PumpTech Global"
            },
            {
                "part_number": "BF-150-WAFER",
                "description": "Butterfly Valve 6 Inch Wafer Type EPDM Liner Class 150 Gear Operated",
                "price": 210.0,
                "supplier": "FluidControl Corp"
            }
        ]

        for p_data in mock_parts:
            # Generate embedding
            logger.info(f"Generating embedding for mock part: {p_data['part_number']}...")
            vector = get_embedding(p_data["description"])
            
            # If embedding API fails (e.g. key missing), create a dummy vector of 768 zeros so database schema doesn't fail
            if not vector:
                logger.warning(f"Creating dummy zero-vector for {p_data['part_number']} (no API key/generation failed).")
                vector = [0.0] * 768

            db_part = Part(
                part_number=p_data["part_number"],
                description=p_data["description"],
                price=p_data["price"],
                supplier=p_data["supplier"],
                embedding=vector
            )
            db.add(db_part)
        
        db.commit()
        logger.info("Successfully seeded parts inventory.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error seeding parts database: {e}", exc_info=True)
