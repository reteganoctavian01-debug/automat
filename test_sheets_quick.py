from src.google_sheets import GoogleSheetsClient
from src.logger import logger

def main():
    try:
        client = GoogleSheetsClient()
        
        # Test row
        test_row = [
            "2025-09-23T12:00:00Z",
            "TEST SOURCE", 
            "Test Report Title",
            "https://example.com",
            "https://example.com/test.pdf",
            "en",
            "Test summary",
            "[]",
            "[]",
            False,
            "Test comparison with Romania",
            "[]",
            "pending"
        ]
        
        success = client.append_rows([test_row])
        if success:
            print("✅ SUCCESS! Check your Google Sheet!")
            print(f"🔗 Sheet URL: {client.get_sheet_url()}")
        else:
            print("❌ Failed to write to sheet")
            
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()