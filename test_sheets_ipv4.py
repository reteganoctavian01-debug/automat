import os
import socket
from pathlib import Path
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Încarcă .env
dotenv_path = Path("config/.env")
if dotenv_path.exists():
    load_dotenv(dotenv_path=dotenv_path)
else:
    load_dotenv()

def force_ipv4():
    """Forțează rezoluția DNS pe IPv4 (evită rutele IPv6 care pot time-out)."""
    original_getaddrinfo = socket.getaddrinfo
    def getaddrinfo_ipv4_only(host, port, family=0, type=0, proto=0, flags=0):
        return original_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)
    socket.getaddrinfo = getaddrinfo_ipv4_only

def get_sheet_titles(service, spreadsheet_id: str):
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    titles = [s["properties"]["title"] for s in meta.get("sheets", [])]
    # normalizăm la lower și fără spații
    return {t.strip().lower(): t for t in titles}  # map[normalized] = original

def ensure_tab(service, spreadsheet_id: str, tab_name: str):
    tab_norm = tab_name.strip().lower()
    titles = get_sheet_titles(service, spreadsheet_id)
    if tab_norm in titles:
        # există deja
        return titles[tab_norm]  # numele original
    try:
        body = {"requests": [{"addSheet": {"properties": {"title": tab_name}}}]}
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body=body).execute()
        return tab_name
    except HttpError as e:
        # Dacă în paralel există, ignorăm
        if "already exists" in str(e).lower():
            # re-citim titlurile
            titles = get_sheet_titles(service, spreadsheet_id)
            if tab_norm in titles:
                return titles[tab_norm]
        raise

def main():
    # IPv4 + timeout mai mare
    force_ipv4()
    socket.setdefaulttimeout(90)

    creds_path = os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH")
    sheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID")
    sheet_tab = (os.getenv("SHEET_NAME", "rapoarte") or "rapoarte").strip()

    print(f"📁 Credentials: {creds_path}")
    print(f"📊 Spreadsheet: {sheet_id}")
    print(f"📑 Tab (requested): {sheet_tab!r}")

    try:
        creds = Credentials.from_service_account_file(
            creds_path, scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )
        sa_email = getattr(creds, "service_account_email", None)
        print(f"👤 Service Account: {sa_email}")

        service = build("sheets", "v4", credentials=creds, cache_discovery=False)

        # Asigură tab-ul (cu fallback dacă există)
        tab_actual = ensure_tab(service, sheet_id, sheet_tab)
        print(f"✅ Using tab: {tab_actual!r}")

        # Header
        headers = [
            "date_detect", "source", "title", "url", "pdf_url", "lang",
            "summary", "bullets_json", "figures_json", "needs_OCR",
            "compare_ro_text", "citations_json", "email_status"
        ]
        got = service.spreadsheets().values().get(
            spreadsheetId=sheet_id, range=f"'{tab_actual}'!A1:M1"
        ).execute()
        values = got.get("values", [])
        if not values or values[0] != headers:
            service.spreadsheets().values().update(
                spreadsheetId=sheet_id,
                range=f"'{tab_actual}'!A1:M1",
                valueInputOption="RAW",
                body={"values": [headers]}
            ).execute()
            print("✅ Headers set/updated")

        # Rând de test
        test_row = [
            "2025-09-23T12:00:00Z", "TEST SOURCE", "Test Report Title",
            "https://example.com", "https://example.com/test.pdf", "en",
            "Test summary", "[]", "[]", False, "Test comparison with Romania", "[]", "pending"
        ]
        service.spreadsheets().values().append(
            spreadsheetId=sheet_id,
            range=f"'{tab_actual}'!A:M",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [test_row]}
        ).execute()

        print("🎉 SUCCESS! Row appended.")
        print(f"🔗 https://docs.google.com/spreadsheets/d/{sheet_id}/edit#gid=0")

    except HttpError as e:
        if "The caller does not have permission" in str(e):
            print("❌ Permission error: dă Share în Google Sheet către Service Account (Editor).")
            print(f"→ Email Service Account: {sa_email}")
        else:
            print(f"❌ HttpError: {e}")
    except Exception as e:
        print(f"❌ Error: {e} ({type(e).__name__})")

if __name__ == "__main__":
    main()