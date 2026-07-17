import requests
from config import FIRECRAWL_API_KEY


class FirecrawlScraper:
    """Scrapes property listing pages using Firecrawl, bypassing bot protections."""

    BASE_URL = "https://api.firecrawl.dev/v1/scrape"

    def __init__(self):
        if not FIRECRAWL_API_KEY:
            raise EnvironmentError("FIRECRAWL_API_KEY is not set.")

    def scrape_url(self, target_url: str) -> str:
        """
        Scrape a property listing URL and return its content as markdown.

        Args:
            target_url: The direct URL of the property listing.

        Returns:
            Markdown string of the main page content.

        Raises:
            Exception: If Firecrawl returns a non-200 response.
        """
        headers = {
            "Authorization": f"Bearer {FIRECRAWL_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "url": target_url,
            "formats": ["markdown"],
            "onlyMainContent": True,
        }

        response = requests.post(self.BASE_URL, json=payload, headers=headers, timeout=60)

        if response.status_code == 200:
            markdown = response.json().get("data", {}).get("markdown", "")
            if not markdown:
                raise ValueError(f"Firecrawl returned empty content for URL: {target_url}")
            return markdown
        else:
            raise Exception(
                f"Firecrawl extraction failed [{response.status_code}]: {response.text}"
            )
