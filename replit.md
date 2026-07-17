# easyfind-automation

A FastAPI backend that automates property listing research for the Indian rental market.

## What it does

**Module 1 — Property Scout** exposes a single API endpoint:

```
POST /api/v1/scout
Body: { "url": "<property listing URL>" }
```

It chains three steps:
1. **Scrape** — Uses [Firecrawl](https://firecrawl.dev) to bypass bot protections and return clean markdown from portals like 99acres, MagicBricks, Housing.com.
2. **Extract** — Passes the markdown to OpenAI GPT-4o with a strict Pydantic schema to pull 20 structured fields (rent, deposit, BHK, floor, owner contact, etc.).
3. **Sync** — Appends the normalized record to the Google Sheet `1UGocHOV_ekLUKaWOWiq6toZteQjgmnYPrAqe1fss4Ho`, tab `April 2026 - March 2027`.

## Stack

- **FastAPI** + **Uvicorn** — web framework
- **Firecrawl** — anti-bot scraping
- **Gemini** (`gemini-2.0-flash`, `google-genai` SDK) — structured extraction via Pydantic
- **gspread** + **google-auth** — Google Sheets integration

## Running locally on Replit

The workflow `Start FastAPI` runs:
```
uvicorn main:app --host 0.0.0.0 --port 5000 --reload
```

## Required Secrets (Replit Secrets)

| Secret | Purpose |
|---|---|
| `FIRECRAWL_API_KEY` | Firecrawl API access |
| `GEMINI_API_KEY` | Gemini 2.0 Flash access |

## Google Credentials

Place your Google Service Account JSON as `credentials.json` in the project root.  
The service account must have **Editor** access to the target Google Sheet.

To inject it securely on Replit, store the raw JSON as a secret named `GOOGLE_CREDENTIALS_JSON` and use the helper script:

```python
# run once to write credentials.json from the secret
import os, json
with open("credentials.json", "w") as f:
    json.dump(json.loads(os.environ["GOOGLE_CREDENTIALS_JSON"]), f)
```

## Project Structure

```
easyfind-automation/
├── main.py                          # FastAPI app & /api/v1/scout endpoint
├── config.py                        # Environment variable loading & validation
├── requirements.txt
├── Dockerfile                       # For Google Cloud Run deployment
├── modules/
│   └── property_scout/
│       ├── crawler.py               # Firecrawl scraping client
│       ├── extractor.py             # OpenAI structured extraction + normalization
│       └── sheets_sync.py           # Google Sheets append logic
└── credentials.json                 # Service account key (not committed to git)
```

## Deployment (Google Cloud Run)

```bash
gcloud builds submit --tag gcr.io/YOUR_PROJECT/easyfind-automation
gcloud run deploy easyfind-automation \
  --image gcr.io/YOUR_PROJECT/easyfind-automation \
  --platform managed \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars FIRECRAWL_API_KEY=...,OPENAI_API_KEY=...
```

## User Preferences

- Keep Module 1 cleanly isolated under `modules/property_scout/`; future modules go in sibling directories.
- Financial values (rent, deposit, maintenance) must always be plain numeric strings after normalization.
