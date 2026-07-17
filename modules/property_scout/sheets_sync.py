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

        Column order matches the live sheet exactly (A → X, 24 columns):

        A  – Date added          → blank (manually entered)
        B  – Onboarding Status   → blank (manually filled)
        C  – Property Location   → location
        D  – Society Name        → apartment_name
        E  – Owner Name          → owner_name
        F  – Contact Info        → owner_contact
        G  – BHK                 → bhk
        H  – Bathrooms           → bathroom
        I  – Balcony             → balcony
        J  – Area                → sqft
        K  – Floor               → floor
        L  – Furnishing Details  → furnishing
        M  – Clients Preferred   → preferred_tenant
        N  – Veg / Non-Veg       → veg_nonveg
        O  – Pets                → pets
        P  – Rent                → rent
        Q  – Maintenance         → maintenance
        R  – Deposit             → deposit
        S  – Available From      → available_from
        T  – Negotiations        → negotiations
        U  – Visit Timings       → blank (manually filled)
        V  – Portal              → portal_name
        W  – Url                 → portal_url
        X  – PID                 → blank (auto-generated)

        Args:
            data: Dictionary matching PropertySchema field names.

        Returns:
            The row number the data was written to.
        """
        spreadsheet = self.client.open_by_key(SHEET_ID)
        worksheet = spreadsheet.worksheet(SHEET_TAB)

        row_data = [
            "",                                  # A – Date added (manual)
            "",                                  # B – Onboarding Status (manual)
            data.get("location", ""),            # C – Property Location
            data.get("apartment_name", ""),      # D – Society Name
            data.get("owner_name", ""),          # E – Owner Name
            data.get("owner_contact", ""),       # F – Contact Info
            data.get("bhk", ""),                 # G – BHK
            data.get("bathroom", ""),            # H – Bathrooms
            data.get("balcony", ""),             # I – Balcony
            data.get("sqft", ""),                # J – Area
            data.get("floor", ""),               # K – Floor
            data.get("furnishing", ""),          # L – Furnishing Details
            data.get("preferred_tenant", ""),    # M – Clients Preferred
            data.get("veg_nonveg", ""),          # N – Veg / Non-Veg
            data.get("pets", ""),                # O – Pets
            data.get("rent", ""),                # P – Rent
            data.get("maintenance", ""),         # Q – Maintenance
            data.get("deposit", ""),             # R – Deposit
            data.get("available_from", ""),      # S – Available From
            "",                                  # T – Negotiations (manual)
            "",                                  # U – Visit Timings (manual)
            data.get("portal_name", ""),         # V – Portal
            data.get("portal_url", ""),          # W – Url
            "",                                  # X – PID (auto-generated)
        ]

        worksheet.append_row(row_data, value_input_option="USER_ENTERED")

        all_rows = worksheet.get_all_values()
        return len(all_rows)
