"""
easyfind-automation — Module 1: Property Scout
FastAPI entry point exposing POST /api/v1/scout
"""

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, HttpUrl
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
    url: HttpUrl


class ScoutResponse(BaseModel):
    status: str
    sheet_row: int
    data: dict


# ---------------------------------------------------------------------------
# Startup Validation
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_validation():
    from config import write_credentials_from_env, validate_config
    import logging
    # Write credentials.json from secret before validation
    try:
        write_credentials_from_env()
    except EnvironmentError as e:
        logging.error(f"[CREDENTIALS] {e}")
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
    Chain: Scrape with Firecrawl → Extract with OpenAI → Normalize → Append to Google Sheets.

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
        raise HTTPException(status_code=422, detail=f"Extraction failed: {e}")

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
