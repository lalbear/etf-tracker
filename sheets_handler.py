import gspread
from oauth2client.service_account import ServiceAccountCredentials
import logging
import datetime

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

CREDENTIALS_FILE = 'service_account.json'
SPREADSHEET_NAME = 'Natural Gas ETF Tracker' # User can change this

def get_client():
    try:
        creds = ServiceAccountCredentials.from_json_keyfile_name(CREDENTIALS_FILE, SCOPES)
        return gspread.authorize(creds)
    except Exception as e:
        logger.error(f"Failed to auth with Google Sheets: {e}")
        return None

def check_date_exists(sheet, date_str):
    """
    Checks if the given date string (YYYY-MM-DD) already exists in the first column.
    Returns True if exists, False otherwise.
    """
    try:
        # Assuming Date is Column A (1)
        # Get all values from col 1
        dates = sheet.col_values(1)
        return date_str in dates
    except Exception as e:
        logger.error(f"Error checking duplicate date: {e}")
        # Fail safe: if we can't read, we shouldn't write blindly? 
        # But we don't want to double write. 
        # Let's assume False but log error.
        return False

def append_row(data_dict):
    """
    Appends a row to the sheet.
    data_dict contains: Date, BOIL, KOLD, HNU, HND, UNG, Net, Price, Note
    """
    client = get_client()
    if not client:
        return False

    try:
        # Open sheet
        # You can open by title or ID. Title is riskier if changed, but easiest setup.
        # Ideally user provides ID in config.
        sh = client.open(SPREADSHEET_NAME)
        worksheet = sh.sheet1 # First sheet
        
        # Check Duplicate
        today_str = str(data_dict['Date'])
        if check_date_exists(worksheet, today_str):
            logger.warning(f"Date {today_str} already exists in sheet. Skipping append.")
            return False

        # Prepare row
        # Order: Date | BOIL | KOLD | HNU | HND | UNG | Net_Contracts | Ref_Price | Contract_Month_Note
        row = [
            today_str,
            data_dict['BOIL'],
            data_dict['KOLD'],
            data_dict['HNU'],
            data_dict['HND'],
            data_dict['UNG'],
            data_dict['Net_Contracts'],
            data_dict['Ref_Price'],
            data_dict.get('Contract_Month_Note', '')
        ]
        
        worksheet.append_row(row)
        logger.info(f"Successfully appended row for {today_str}")
        return True

    except Exception as e:
        logger.error(f"Error appending to sheet: {e}")
        return False
