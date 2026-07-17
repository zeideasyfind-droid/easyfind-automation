import os
import json
from dotenv import load_dotenv

load_dotenv()

# API Keys
FIRECRAWL_API_KEY: str = os.getenv("FIRECRAWL_API_KEY", "")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")  # kept for reference; Vertex AI uses ADC

# Vertex AI
VERTEX_PROJECT: str = os.getenv("VERTEX_PROJECT", "easyfind-webhook")
VERTEX_LOCATION: str = os.getenv("VERTEX_LOCATION", "us-central1")

# Google Sheets
GOOGLE_CREDENTIALS_PATH: str = os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json")
SHEET_ID: str = os.getenv("SHEET_ID", "1UGocHOV_ekLUKaWOWiq6toZteQjgmnYPrAqe1fss4Ho")
SHEET_TAB: str = os.getenv("SHEET_TAB", "April 2026 - March 2027")


def write_credentials_from_env():
    """
    Write credentials.json from the GOOGLE_SERVICE_ACCOUNT_JSON secret if the
    file doesn't already exist. Safe to call multiple times.
    """
    if os.path.exists(GOOGLE_CREDENTIALS_PATH):
        return
    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not raw:
        return
    try:
        parsed = json.loads(raw)
        with open(GOOGLE_CREDENTIALS_PATH, "w") as f:
            json.dump(parsed, f)
    except json.JSONDecodeError as e:
        raise EnvironmentError(
            f"GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON: {e}"
        )


def validate_config():
    missing = []
    if not FIRECRAWL_API_KEY:
        missing.append("FIRECRAWL_API_KEY")
    if not GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    if not os.path.exists(GOOGLE_CREDENTIALS_PATH):
        missing.append(
            f"credentials.json (expected at '{GOOGLE_CREDENTIALS_PATH}', "
            "or set GOOGLE_SERVICE_ACCOUNT_JSON secret)"
        )
    if missing:
        raise EnvironmentError(
            f"Missing required configuration: {', '.join(missing)}. "
            "Set these as Replit Secrets or in a .env file."
        )
