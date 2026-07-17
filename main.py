"""
easyfind-automation — Module 1: Property Scout
FastAPI entry point exposing POST /api/v1/scout
"""

import os
import json
import logging
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator
import uvicorn

from modules.property_scout.crawler import FirecrawlScraper
from modules.property_scout.extractor import PropertyExtractor
from modules.property_scout.sheets_sync import GoogleSheetsSync

app = FastAPI(
    title="EasyFind Automation — Property Scout",
    description="Scrape → Extract → Normalize → Append property listings to Google Sheets.",
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------

class ScoutRequest(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def must_be_http_url(cls, v: str) -> str:
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("url must start with http:// or https://")
        return v


class ScoutResponse(BaseModel):
    status: str
    sheet_row: int
    data: dict


# ---------------------------------------------------------------------------
# Startup: Authentication & Config Validation
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_handler():
    """
    Dynamic credential resolution (priority order):

    1. GOOGLE_APPLICATION_CREDENTIALS already set → use it directly (Cloud Run
       with mounted secret, or local dev with an explicit path).
    2. GOOGLE_SERVICE_ACCOUNT_JSON secret exists → write credentials.json to an
       absolute path and set GOOGLE_APPLICATION_CREDENTIALS at runtime.
    3. Neither is present → fall back to Application Default Credentials (ADC),
       which Cloud Run satisfies automatically via its attached service account.
    """
    if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        logging.info("[AUTH] Using existing GOOGLE_APPLICATION_CREDENTIALS path.")
    else:
        raw_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
        if raw_json:
            creds_path = "/home/runner/workspace/credentials.json"
            try:
                parsed = json.loads(raw_json)
                with open(creds_path, "w") as f:
                    json.dump(parsed, f)
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = creds_path
                logging.info(f"[AUTH] Wrote credentials.json → set GOOGLE_APPLICATION_CREDENTIALS={creds_path}")
            except json.JSONDecodeError as e:
                logging.error(f"[AUTH] GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON: {e}")
        else:
            logging.info("[AUTH] No explicit credentials found — falling back to Application Default Credentials (ADC).")

    # Config validation
    from config import validate_config
    try:
        validate_config()
    except EnvironmentError as e:
        logging.error(f"[CONFIG] {e}")


# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok", "service": "easyfind-property-scout"}


# ---------------------------------------------------------------------------
# Core Scout Endpoint
# ---------------------------------------------------------------------------

@app.post("/api/v1/scout", response_model=ScoutResponse)
async def scout_property(request: ScoutRequest):
    """
    Chain: Scrape with Firecrawl → Extract with Vertex AI Gemini → Normalize → Append to Google Sheets.

    Request body:
        { "url": "https://www.magicbricks.com/property-for-rent/..." }

    Returns:
        Structured property JSON + the sheet row it was written to.
    """
    target_url = str(request.url)

    # Step 1 — Scrape
    try:
        scraper = FirecrawlScraper()
        markdown = scraper.scrape_url(target_url)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Scraping failed: {e}")

    # Step 2 — Extract & Normalize
    try:
        extractor = PropertyExtractor()
        property_data = extractor.extract(markdown, target_url)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction failed: {e}")

    # Step 3 — Append to Google Sheets
    try:
        sheets = GoogleSheetsSync()
        row_number = sheets.append_property(property_data.model_dump())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Google Sheets sync failed: {e}")

    return ScoutResponse(
        status="success",
        sheet_row=row_number,
        data=property_data.model_dump(),
    )


# ---------------------------------------------------------------------------
# Local dev entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=5000, reload=True)
