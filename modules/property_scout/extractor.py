import re
import json
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from config import GEMINI_API_KEY


# ---------------------------------------------------------------------------
# Data Contract  (fields ordered to match sheet columns A→X)
# ---------------------------------------------------------------------------

class PropertySchema(BaseModel):
    # --- Sheet cols C-K ---
    location: str = Field(..., description="Specific micro-market/locality (e.g., 'Kasavanahalli', 'Horamavu')")
    apartment_name: str = Field(..., description="Name of the gated community/building (e.g., 'Sandeep Square')")
    owner_name: str = Field(..., description="Name of the poster/owner if listed")
    owner_contact: str = Field(..., description="Contact numbers found in the text")
    bhk: str = Field(..., description="Number of bedrooms — digit only (e.g., '2', '3', '4')")
    bathroom: str = Field(..., description="Number of bathrooms (e.g., '2', '3')")
    balcony: str = Field(..., description="Number of balconies (e.g., '1', '2')")
    sqft: str = Field(..., description="Super built-up or carpet area in sq ft — numbers only (e.g., '1200')")
    floor: str = Field(..., description="Current floor / Total floors (e.g., '3/5', 'Ground/4', '2/8')")

    # --- Sheet col L ---
    furnishing: str = Field(..., description="Furnishing status (e.g., 'Fully Furnished', 'Semi Furnished', 'Unfurnished')")

    # --- Sheet cols M-O ---
    preferred_tenant: str = Field(..., description="Tenant preference (e.g., 'Family', 'Bachelors', 'Anyone')")
    veg_nonveg: str = Field(..., description="Food preference policy (e.g., 'Any', 'Veg only', 'Veg or egg')")
    pets: str = Field(..., description="Pet policy (e.g., 'Allowed', 'Not allowed', 'Small pet')")

    # --- Sheet cols P-S ---
    rent: str = Field(..., description="Monthly rent — plain numeric string (e.g., '45000')")
    maintenance: str = Field(..., description="Maintenance cost — numeric string, or 'Included' if part of rent")
    deposit: str = Field(..., description="Security deposit — plain numeric string (e.g., '200000')")
    available_from: str = Field(..., description="Availability date or state (e.g., 'Immediate', '2026-05-01')")

    # --- Sheet col T ---
    negotiations: str = Field(..., description="Negotiation terms if mentioned (e.g., 'Slightly negotiable', 'Fixed', 'Negotiable on deposit')")

    # --- Sheet cols V-W ---
    portal_name: str = Field(..., description="Name of the portal (e.g., '99acres', 'MagicBricks', 'Housing', 'MyGate')")
    portal_url: str = Field(..., description="The direct URL of the property listing")

    # --- Extra fields (extracted for completeness, not written to sheet) ---
    utility: str = Field(..., description="Availability of utility/servant room (e.g., 'Yes', 'No')")
    apartment_type: str = Field(..., description="Property type: Multi-storey Apartment, Independent House, Villa, Penthouse")
    maps_link: str = Field(..., description="Google Maps URL if present in metadata or text")


# ---------------------------------------------------------------------------
# Normalization Helpers
# ---------------------------------------------------------------------------

def normalize_financials(value: str) -> str:
    """
    Converts formats like 'Rs. 45k', '45,000/-', '2.5 Lakhs' into clean numeric strings.
    """
    if not value or value.lower().strip() in ["none", "na", "n/a", ""]:
        return ""

    if "included" in value.lower() or "incl" in value.lower():
        return "Included"

    cleaned = (
        value.lower()
        .replace(",", "")
        .replace("/-", "")
        .replace("₹", "")
        .replace("rs.", "")
        .strip()
    )

    if "lakh" in cleaned or cleaned.endswith("l"):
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
Given raw markdown content from a property listing page, extract every field below and return ONLY a valid JSON object — no markdown fences, no commentary.

Fields to extract:
location, apartment_name, owner_name, owner_contact, bhk, bathroom, balcony, sqft, floor,
furnishing, preferred_tenant, veg_nonveg, pets,
rent, maintenance, deposit, available_from, negotiations,
portal_name, portal_url,
utility, apartment_type, maps_link

Rules:
- Extract ONLY what is explicitly stated; never guess or fabricate.
- Missing / not mentioned fields → empty string "".
- rent / deposit → plain numeric string (e.g. "45000"). Handle "65k" → "65000", "2.5L" → "250000".
- maintenance → numeric string, or "Included" if explicitly stated as included in rent.
- floor → "CurrentFloor/TotalFloors" format (e.g. "3/5", "Ground/4").
- bhk → digit only (e.g. "3", not "3BHK").
- furnishing → normalize to one of: "Fully Furnished", "Semi Furnished", "Unfurnished", or a brief description if unusual.
- veg_nonveg → normalize to one of: "Any", "Veg only", "Veg or egg" — leave blank if not mentioned.
- pets → normalize to one of: "Allowed", "Not allowed", or a brief note (e.g. "Small pet allowed").
- preferred_tenant → normalize to one of: "Family", "Bachelors", "Anyone", or a brief description.
- negotiations → brief note on negotiability if mentioned; blank if not.
- portal_url → always set to the Source URL provided.
- portal_name → infer from the URL domain (e.g. "99acres", "MagicBricks", "Housing", "MyGate", "CommonFloor").
- Return ONLY the JSON object."""


# ---------------------------------------------------------------------------
# LLM Extraction
# ---------------------------------------------------------------------------

class PropertyExtractor:
    """Extracts structured property data from raw markdown using Gemini 2.0 Flash."""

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
