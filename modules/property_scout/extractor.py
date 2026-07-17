import re
from typing import Optional
from pydantic import BaseModel, Field
from openai import OpenAI
from config import OPENAI_API_KEY


# ---------------------------------------------------------------------------
# Data Contract
# ---------------------------------------------------------------------------

class PropertySchema(BaseModel):
    portal_name: str = Field(..., description="Name of the portal (e.g., 99acres, MagicBricks, Housing)")
    portal_url: str = Field(..., description="The direct URL of the property listing provided")
    bhk: str = Field(..., description="Number of bedrooms, normalized to integer string (e.g., '2', '3', '4')")
    bathroom: str = Field(..., description="Number of bathrooms (e.g., '2', '3')")
    balcony: str = Field(..., description="Number of balconies (e.g., '1', '2')")
    utility: str = Field(..., description="Availability of utility area or servant room (e.g., 'Yes', 'No')")
    rent: str = Field(..., description="Monthly rent normalized as a clean number string without characters (e.g., '45000')")
    maintenance: str = Field(..., description="Maintenance cost normalized to numeric string. If included in rent, explicitly state 'Included'")
    deposit: str = Field(..., description="Security deposit normalized to numeric string (e.g., '200000')")
    sqft: str = Field(..., description="Super built-up or carpet area in numbers only (e.g., '1200')")
    floor: str = Field(..., description="Current floor / Total floors format (e.g., '3/5', 'Ground/4', '2/8')")
    available_from: str = Field(..., description="Date or availability state (e.g., 'Immediate', '2026-05-01')")
    preferred_tenant: str = Field(..., description="Tenant preference (e.g., 'Family', 'Bachelors', 'Anyone')")
    pets: str = Field(..., description="Pet policy details if mentioned, otherwise leave blank")
    apartment_type: str = Field(..., description="Type: Multi-storey Apartment, Independent House, Villa, Penthouse")
    apartment_name: str = Field(..., description="Name of the gated community/building (e.g., 'Sandeep Square')")
    owner_name: str = Field(..., description="Name of the poster/owner if listed")
    owner_contact: str = Field(..., description="Contact numbers found in the text")
    location: str = Field(..., description="Specific micro-market/locality (e.g., 'Kasavanahalli', 'Horamavu')")
    maps_link: str = Field(..., description="Google Maps URL if extracted directly from metadata or text")


# ---------------------------------------------------------------------------
# Normalization Helpers
# ---------------------------------------------------------------------------

def normalize_financials(value: str) -> str:
    """
    Advanced Normalization Engine:
    Converts formats like 'Rs. 45k', '45,000/-', '2.5 Lakhs' into clean standard numbers.
    """
    if not value or value.lower().strip() in ["none", "na", "n/a", ""]:
        return ""

    # Preserve explicit "Included" label
    if "included" in value.lower():
        return "Included"

    cleaned = value.lower().replace(",", "").replace("/-", "").replace("₹", "").replace("rs.", "").strip()

    # Handle Lakhs conversion
    if "lakh" in cleaned:
        num_part = re.findall(r"[-+]?\d*\.\d+|\d+", cleaned)
        if num_part:
            return str(int(float(num_part[0]) * 100_000))

    # Handle K (Thousands) conversion
    if "k" in cleaned:
        num_part = re.findall(r"[-+]?\d*\.\d+|\d+", cleaned)
        if num_part:
            return str(int(float(num_part[0]) * 1_000))

    # Standard numerical extraction
    digits = re.findall(r"\d+", cleaned)
    return digits[0] if digits else value.strip()


def _post_normalize(data: dict) -> dict:
    """Apply financial normalization to monetary fields after LLM extraction."""
    financial_fields = ["rent", "maintenance", "deposit"]
    for field in financial_fields:
        if field in data and data[field] and data[field].lower() != "included":
            data[field] = normalize_financials(data[field])
    return data


# ---------------------------------------------------------------------------
# LLM Extraction
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a precise property data extraction agent for the Indian real estate market.
Given raw markdown content from a property listing page, extract every field from the provided JSON schema.

Rules:
- Extract ONLY what is explicitly stated in the content; do not guess or fabricate values.
- For any field that is genuinely absent, return an empty string "".
- Rent, Deposit, and Maintenance must be plain numeric strings (e.g. "45000"), unless Maintenance is included in rent (return "Included").
- Floor format must be "CurrentFloor/TotalFloors" (e.g. "3/5", "Ground/4").
- BHK must be the digit only (e.g. "3", not "3BHK").
- Return ONLY the JSON object — no commentary, no markdown fences.
"""


class PropertyExtractor:
    """Extracts structured property data from raw markdown using OpenAI structured outputs."""

    def __init__(self):
        if not OPENAI_API_KEY:
            raise EnvironmentError("OPENAI_API_KEY is not set.")
        self.client = OpenAI(api_key=OPENAI_API_KEY)

    def extract(self, markdown_content: str, source_url: str) -> PropertySchema:
        """
        Parse property details from markdown and return a validated PropertySchema.

        Args:
            markdown_content: Raw markdown from Firecrawl.
            source_url: The original listing URL (injected into portal_url field).

        Returns:
            A fully validated and normalized PropertySchema instance.
        """
        user_message = (
            f"Source URL: {source_url}\n\n"
            f"---BEGIN LISTING CONTENT---\n{markdown_content[:12000]}\n---END LISTING CONTENT---"
        )

        response = self.client.beta.chat.completions.parse(
            model="gpt-4o-2024-08-06",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            response_format=PropertySchema,
            temperature=0,
        )

        parsed: PropertySchema = response.choices[0].message.parsed

        # Ensure portal_url is always the original URL
        data = parsed.model_dump()
        data["portal_url"] = source_url

        # Apply post-extraction financial normalization
        data = _post_normalize(data)

        return PropertySchema(**data)
