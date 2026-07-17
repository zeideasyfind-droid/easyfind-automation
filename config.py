import os
from dotenv import load_dotenv

load_dotenv()

# API Keys
FIRECRAWL_API_KEY: str = os.getenv("FIRECRAWL_API_KEY", "")
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

# Google Sheets
GOOGLE_CREDENTIALS_PATH: str = os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json")
SHEET_ID: str = "1UGocHOV_ekLUKaWOWiq6toZteQjgmnYPrAqe1fss4Ho"
SHEET_TAB: str = "April 2026 - March 2027"

# Validate required keys at startup
def validate_config():
    missing = []
    if not FIRECRAWL_API_KEY:
        missing.append("FIRECRAWL_API_KEY")
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not os.path.exists(GOOGLE_CREDENTIALS_PATH):
        missing.append(f"credentials.json (expected at '{GOOGLE_CREDENTIALS_PATH}')")
    if missing:
        raise EnvironmentError(
            f"Missing required configuration: {', '.join(missing)}. "
            "Set these as Replit Secrets or in a .env file."
        )
