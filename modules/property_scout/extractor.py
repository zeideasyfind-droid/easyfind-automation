import re
import json
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from config import GEMINI_API_KEY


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

    if "included" in value.lower():
        return "Included"

    cleaned = (
        value.lower()
        .replace(",", "")
        .replace("/-", "")
        .replace("₹", "")
        .replace("rs.", "")
        .strip()
    )

    if "lakh" in cleaned:
        num_part = re.findall(r"[-+]?\d*\.\d+|\d+", cleaned)
        if num_part:
            return str(int(float(num_part[0]) * 100_000))

    if "k" in cleaned:
        num_part = re.findall(r"[-+]?\d*\.\d+|\d+", cleaned)
        if num_part:
            return str(int(float(num_part[0]) * 1_000))

    digits = re.findall(r"\d+", cleaned)
    return digits[0] if digits else value.strip()


def _post_normalize(data: dict) -> dict:
    """Apply financial normalization to monetary fields after LLM extraction."""
    for field in ("rent", "maintenance", "deposit"):
        if data.get(field) and data[field].lower() != "included":
            data[field] = normalize_financials(data[field])
    return data


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a precise property data extraction agent for the Indian real estate market.
Given raw markdown content from a property listing page, extract every field listed below and return ONLY a valid JSON object — no markdown fences, no commentary.

Fields to extract:
portal_name, portal_url, bhk, bathroom, balcony, utility, rent, maintenance, deposit,
sqft, floor, available_from, preferred_tenant, pets, apartment_type, apartment_name,
owner_name, owner_contact, location, maps_link

Rules:
- Extract ONLY what is explicitly stated; do not guess or fabricate values.
- Missing fields → empty string "".
- rent / deposit / maintenance → plain numeric string (e.g. "45000"). If maintenance is included in rent, use "Included".
- floor → "CurrentFloor/TotalFloors" format (e.g. "3/5", "Ground/4").
- bhk → digit only (e.g. "3", not "3BHK").
- portal_url → always set to the Source URL provided.
- Return ONLY the JSON object."""


# ---------------------------------------------------------------------------
# LLM Extraction
# ---------------------------------------------------------------------------

class PropertyExtractor:
    """Extracts structured property data from raw markdown using Gemini."""

    MODEL = "gemini-2.0-flash"

    def __init__(self):
        if not GEMINI_API_KEY:
            raise EnvironmentError("GEMINI_API_KEY is not set.")
        self.client = genai.Client(api_key=GEMINI_API_KEY)

    def extract(self, markdown_content: str, source_url: str) -> PropertySchema:
        """
        Parse property details from markdown and return a validated PropertySchema.

        Args:
            markdown_content: Raw markdown from Firecrawl.
            source_url: The original listing URL (always injected into portal_url).

        Returns:
            A fully validated and normalized PropertySchema instance.
        """
        user_message = (
            f"Source URL: {source_url}\n\n"
            f"---BEGIN LISTING CONTENT---\n{markdown_content[:12000]}\n---END LISTING CONTENT---"
        )

        response = self.client.models.generate_content(
            model=self.MODEL,
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0,
                response_mime_type="application/json",
            ),
        )

        raw_json = response.text.strip()

        # Strip markdown fences defensively
        if raw_json.startswith("```"):
            raw_json = re.sub(r"^```[a-z]*\n?", "", raw_json)
            raw_json = re.sub(r"\n?```$", "", raw_json).strip()

        data = json.loads(raw_json)

        # Always override portal_url with the actual source
        data["portal_url"] = source_url

        # Post-extraction financial normalization
        data = _post_normalize(data)

        return PropertySchema(**data)
