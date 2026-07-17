import gspread
from google.oauth2.service_account import Credentials
from typing import Dict, Any
from config import GOOGLE_CREDENTIALS_PATH, SHEET_ID, SHEET_TAB


class GoogleSheetsSync:
    """Appends extracted property records to the master Google Sheet."""

    SCOPES = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]

    def __init__(self):
        self.creds = Credentials.from_service_account_file(
            GOOGLE_CREDENTIALS_PATH, scopes=self.SCOPES
        )
        self.client = gspread.authorize(self.creds)

    def append_property(self, data: Dict[str, Any]) -> int:
        """
        Append a property record to the tracking sheet.

        Args:
            data: Dictionary matching PropertySchema field names.

        Returns:
            The row number the data was written to.
        """
        spreadsheet = self.client.open_by_key(SHEET_ID)
        worksheet = spreadsheet.worksheet(SHEET_TAB)

        # Column order matches the schema sequence exactly
        row_data = [
            data.get("portal_name", ""),
            data.get("portal_url", ""),
            data.get("bhk", ""),
            data.get("bathroom", ""),
            data.get("balcony", ""),
            data.get("utility", ""),
            data.get("rent", ""),
            data.get("maintenance", ""),
            data.get("deposit", ""),
            data.get("sqft", ""),
            data.get("floor", ""),
            data.get("available_from", ""),
            data.get("preferred_tenant", ""),
            data.get("pets", ""),
            data.get("apartment_type", ""),
            data.get("apartment_name", ""),
            data.get("owner_name", ""),
            data.get("owner_contact", ""),
            data.get("location", ""),
            data.get("maps_link", ""),
        ]

        worksheet.append_row(row_data, value_input_option="USER_ENTERED")

        # Return the row index written (len of all values after append)
        all_rows = worksheet.get_all_values()
        return len(all_rows)
