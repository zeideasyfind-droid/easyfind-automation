import re
import json
import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig
from pydantic import BaseModel, Field
from config import VERTEX_PROJECT, VERTEX_LOCATION


# ---------------------------------------------------------------------------
# Vertex AI Initialisation
# ---------------------------------------------------------------------------

vertexai.init(project=VERTEX_PROJECT, location=VERTEX_LOCATION)


# ---------------------------------------------------------------------------
# Data Contract
# (fields match the exact 22-key OpenAPI response_schema below)
# ---------------------------------------------------------------------------

class PropertySchema(BaseModel):
    # Portal identity
    portal_name: str = Field(..., description="Name of the portal (e.g., '99acres', 'MagicBricks', 'MyGate')")
    portal_url: str = Field(..., description="Direct URL of the property listing")

    # Unit specs
    bhk: str = Field(..., description="Bedrooms — digit only (e.g., '2', '3')")
    bathroom: str = Field(..., description="Number of bathrooms (e.g., '2')")
    balcony: str = Field(..., description="Number of balconies (e.g., '1')")
    utility: str = Field(..., description="Utility/servant room availability ('Yes' or 'No')")
    sqft: str = Field(..., description="Area in sq ft — numbers only (e.g., '1200')")
    floor: str = Field(..., description="CurrentFloor/TotalFloors (e.g., '3/5', 'Ground/4')")
    furnishing: str = Field(..., description="'Fully Furnished', 'Semi Furnished', or 'Unfurnished'")
    apartment_type: str = Field(..., description="Multi-storey Apartment / Independent House / Villa / Penthouse")
    apartment_name: str = Field(..., description="Gated community or building name (e.g., 'Sandeep Square')")

    # Financials
    rent: str = Field(..., description="Monthly rent — plain numeric string (e.g., '45000')")
    maintenance: str = Field(..., description="Maintenance cost — numeric string, or 'Included'")
    deposit: str = Field(..., description="Security deposit — plain numeric string (e.g., '200000')")

    # Availability & tenant policy
    available_from: str = Field(..., description="Date or state (e.g., 'Immediate', '2026-05-01')")
    preferred_tenant: str = Field(..., description="'Family', 'Bachelors', 'Anyone', or a brief description")
    pets: str = Field(..., description="'Allowed', 'Not allowed', or a brief note")
    veg_nonveg: str = Field(..., description="'Any', 'Veg only', or 'Veg or egg'")

    # Owner
    owner_name: str = Field(..., description="Name of the poster/owner")
    owner_contact: str = Field(..., description="Contact number(s)")

    # Location
    location: str = Field(..., description="Micro-market/locality (e.g., 'Kasavanahalli')")
    maps_link: str = Field(..., description="Google Maps URL if present in the listing")


# ---------------------------------------------------------------------------
# OpenAPI response_schema (22 string fields — enforces structured output)
# ---------------------------------------------------------------------------

_SCHEMA_FIELDS = [
    "portal_name", "portal_url", "bhk", "bathroom", "balcony", "utility",
    "rent", "maintenance", "deposit", "sqft", "floor", "available_from",
    "preferred_tenant", "pets", "apartment_type", "apartment_name",
    "owner_name", "owner_contact", "location", "maps_link",
    "furnishing", "veg_nonveg",
]

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {field: {"type": "string"} for field in _SCHEMA_FIELDS},
    "required": _SCHEMA_FIELDS,
}


# ---------------------------------------------------------------------------
# Normalization Helpers
# ---------------------------------------------------------------------------

def normalize_financials(value: str) -> str:
    """
    Converts formats like 'Rs. 45k', '45,000/-', '2.5 Lakhs' into clean numeric strings.
    """
    if not value or value.lower().strip() in ["none", "na", "n/a", ""]:
        return ""

    if any(word in value.lower() for word in ("included", "incl", "inc")):
        return "Included"

    cleaned = (
        value.lower()
        .replace(",", "")
        .replace("/-", "")
        .replace("₹", "")
        .replace("rs.", "")
        .strip()
    )

    if "lakh" in cleaned or (cleaned.endswith("l") and not cleaned.endswith("al")):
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
        val = data.get(field, "")
        if val and val.lower() not in ("included", "incl", "inc"):
            data[field] = normalize_financials(val)
    return data


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a precise property data extraction agent for the Indian real estate market.
Given raw markdown from a property listing page, extract every field and return a valid JSON object.

Normalisation rules:
- Missing / not mentioned fields → empty string "".
- rent / deposit → plain numeric string (e.g. "45000"). Convert: "65k" → "65000", "2.5L" → "250000".
- maintenance → numeric string, or "Included" if explicitly stated as part of rent.
- floor → "CurrentFloor/TotalFloors" (e.g. "3/5", "Ground/4").
- bhk → digit only (e.g. "3", not "3BHK").
- furnishing → one of: "Fully Furnished", "Semi Furnished", "Unfurnished".
- veg_nonveg → one of: "Any", "Veg only", "Veg or egg" — blank if not mentioned.
- pets → "Allowed", "Not allowed", or a brief note.
- preferred_tenant → "Family", "Bachelors", "Anyone", or a brief description.
- portal_name → infer from URL domain (e.g. "99acres", "MagicBricks", "Housing", "MyGate").
- portal_url → always set to the Source URL provided."""


# ---------------------------------------------------------------------------
# Extractor
# ---------------------------------------------------------------------------

class PropertyExtractor:
    """Extracts structured property data using Vertex AI Gemini 1.5 Flash."""

    def __init__(self):
        self.model = GenerativeModel(
            model_name="gemini-1.5-flash",
            system_instruction=SYSTEM_PROMPT,
        )
        self.generation_config = GenerationConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=RESPONSE_SCHEMA,
        )

    def extract(self, markdown_content: str, source_url: str) -> PropertySchema:
        """
        Parse property details from markdown and return a validated PropertySchema.

        Args:
            markdown_content: Raw markdown from Firecrawl.
            source_url: Original listing URL — always injected into portal_url.

        Returns:
            A fully validated and normalized PropertySchema instance.
        """
        user_message = (
            f"Source URL: {source_url}\n\n"
            f"---BEGIN LISTING CONTENT---\n{markdown_content[:12000]}\n---END LISTING CONTENT---"
        )

        response = self.model.generate_content(
            contents=user_message,
            generation_config=self.generation_config,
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
