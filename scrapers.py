import requests
from bs4 import BeautifulSoup
from datetime import datetime
import re
from fake_useragent import UserAgent
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

ua = UserAgent()

def get_headers():
    """Returns headers with a random user agent to avoid blocking."""
    return {
        'User-Agent': ua.random,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Connection': 'keep-alive',
    }

def clean_number(text):
    """
    Cleans a string to extract float/int values. 
    Removes commas, currency symbols, etc.
    """
    if not text:
        return 0.0
    
    # Remove currency symbols and commas
    clean_text = text.replace('$', '').replace(',', '').strip()
    
    # Handle percentages
    if '%' in clean_text:
        clean_text = clean_text.replace('%', '')
        try:
            return float(clean_text) / 100.0
        except ValueError:
            pass

    try:
        return float(clean_text)
    except ValueError:
        logger.warning(f"Could not convert '{text}' to number.")
        return 0.0

def parse_date(date_str, fmt_list=None):
    """
    Tries to parse a date string using multiple formats.
    Returns a datetime object or None.
    """
    if fmt_list is None:
        fmt_list = ['%m/%d/%Y', '%Y-%m-%d', '%B %d, %Y', '%b %d, %Y', '%d-%b-%Y']
    
    clean_str = date_str.strip()
    for fmt in fmt_list:
        try:
            return datetime.strptime(clean_str, fmt).date()
        except ValueError:
            continue
    logger.error(f"Could not parse date: {date_str}")
    return None

def get_proshares_data(ticker):
    """
    Scrapes BOIL or KOLD data from ProShares.
    Returns: {
        'contracts': float,
        'as_of_date': datetime.date object
    }
    """
    url_map = {
        'BOIL': 'https://www.proshares.com/our-etfs/leveraged-and-inverse/boil',
        'KOLD': 'https://www.proshares.com/our-etfs/leveraged-and-inverse/kold'
    }
    
    url = url_map.get(ticker)
    if not url:
        raise ValueError(f"Unknown ticker: {ticker}")
        
    try:
        response = requests.get(url, headers=get_headers(), timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        # 1. Find "As of" Date
        # Usually in a div or h2 with class related to holdings date
        # Based on typical ProShares layout, it might be "Holdings as of MM/DD/YYYY"
        # We need to look for patterns.
        
        date_obj = None
        # Heuristic search for date
        page_text = soup.get_text()
        # Handle newlines between "Holdings" and "as of"
        date_match = re.search(r'Holdings\s+as\s+of\s+(\d{1,2}/\d{1,2}/\d{4})', page_text, re.IGNORECASE)
        if date_match:
            date_str = date_match.group(1)
            date_obj = parse_date(date_str)
        
        if not date_obj:
            # Try specific selector if available
            # Note: ProShares structure can change, regex is often safer for the text "Holdings as of"
            pass

        # 2. Find "Natural Gas Futures" row and "Shares/Contracts"
        # We look for a table, then rows.
        contracts = 0.0
        
        # Strategy: Find all elements containing "NATURAL GAS" or "Natural Gas"
        # The page uses "NATURAL GAS FUTR"
        target_rows = soup.find_all(string=re.compile("NATURAL GAS", re.IGNORECASE))
        
        for item in target_rows:
            # Traverse up to the row container (tr or div)
            row = item.find_parent('tr')
            if row:
                cells = row.find_all('td')
                # Columns: Exposure Weight, Ticker, Description, Exposure Value, Market Value, Shares/Contracts, SEDOL
                # Index: 0, 1, 2, 3, 4, 5, 6
                
                # Check if this row actually looks like the data row
                if len(cells) >= 6:
                     # Verify description column (index 2) contains expected text to be sure
                     if "NATURAL GAS" in cells[2].get_text(strip=True).upper():
                        val_text = cells[5].get_text(strip=True)
                        contracts += clean_number(val_text)
                            
        return {
            'ticker': ticker,
            'contracts': contracts,
            'as_of_date': date_obj,
            'raw_date': str(date_obj)
        }

    except Exception as e:
        logger.error(f"Error scraping {ticker}: {e}")
        return None

def get_ung_data():
    """
    Scrapes UNG data from USCF using their internal API.
    Requires 2 steps:
    1. Get Bearer Token from api_key.php
    2. Call MarketingAPI to get JSON holdings.
    """
    token_url = "https://www.uscfinvestments.com/site-template/assets/javascript/api_key.php"
    api_url = "https://secure.alpsinc.com/MarketingAPI/api/v1/holding/ung/full"
    
    try:
        # Step 1: Get Token
        # Must provide Referer
        headers = get_headers()
        headers['Referer'] = "https://www.uscfinvestments.com/holdings/ung"
        
        resp_token = requests.get(token_url, headers=headers, timeout=15)
        resp_token.raise_for_status()
        
        # Regex for token
        token_match = re.search(r"var token = '([^']+)';", resp_token.text)
        if not token_match:
            logger.error("Could not find UNG token in api_key.php")
            return None
        
        token = token_match.group(1)
        
        # Step 2: Get Holdings
        api_headers = get_headers()
        api_headers['Authorization'] = f"Bearer {token}"
        api_headers['Referer'] = "https://www.uscfinvestments.com/holdings/ung"
        
        resp_api = requests.get(api_url, headers=api_headers, timeout=15)
        resp_api.raise_for_status()
        data = resp_api.json()
        
        # Parse JSON
        # Structure is list of objects
        futures_qty = 0.0
        futures_mv = 0.0
        net_swaps_mv = 0.0
        as_of_date = None
        
        for item in data:
            # Check for date in first item
            if not as_of_date and item.get('asofdate'):
                # Format likely "2026-01-13T06:00:00"
                as_of_date = parse_date(item.get('asofdate').split('T')[0])
                
            desc = item.get('name', '').upper()
            qty = clean_number(str(item.get('shares', 0)))
            mv = clean_number(str(item.get('marketvalue', 0)))
            price = clean_number(str(item.get('contractprice', 0)))
            
            # Identify Futures
            # User example: "NATURAL GAS FUTR Feb26"
            if "NATURAL GAS FUTR" in desc:
                futures_qty += qty
                futures_mv += mv
                if price > 0:
                    ref_price = price
            
            # Identify Swaps
            # User: "Net Swaps Value"
            # Look for holdingtypeabbrev = SWAP or "SWAP" in name
            # The JSON showed "holdingtypeabbrev":"SWAP"
            htype = item.get('holdingtypeabbrev', '').upper()
            if htype == 'SWAP':
                net_swaps_mv += mv
                
        return {
            'futures_qty': futures_qty,
            'futures_value': futures_mv,
            'net_swaps_value': net_swaps_mv,
            'ref_price': ref_price,
            'as_of_date': as_of_date
        }

    except Exception as e:
        logger.error(f"Error scraping UNG: {e}")
        return None

def get_betapro_data(ticker):
    """
    Scrapes HNU/HND Net Assets (AUM) from BetaPro.
    Returns: {
        'net_assets': float,
        'as_of_date': datetime.date object
    }
    """
    url_map = {
        'HNU': 'https://betapro.ca/product/hnu',
        'HND': 'https://betapro.ca/product/hnd'
    }
    url = url_map.get(ticker)
    
    try:
        response = requests.get(url, headers=get_headers(), timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        # BetaPro structure
        # Key: "Net Assets" label, value nearby.
        # Date: "As at ..."
        
        date_obj = None
        net_assets = 0.0

        # Find "Net Assets"
        # Often in a definition list <dl> or table
        target_elem = soup.find(string=re.compile("Net Assets", re.IGNORECASE))
        if target_elem:
            # Look for the value in siblings or parent's siblings
            # Case 1: <td>Net Assets</td><td>$123...</td>
            # Case 2: <p>Net Assets: $123...</p>
            
            parent = target_elem.find_parent()
            # Try next sibling
            if parent:
                # Iterate siblings
                for sib in parent.next_siblings:
                    text_content = ""
                    if sib.string:
                        text_content = sib.string
                    elif hasattr(sib, 'get_text'):
                        text_content = sib.get_text()
                    
                    if text_content:
                        # Use regex to find the first dollar amount or number with commas
                        # e.g. $288,223,499
                        # We look for digits and commas, optionally starting with $
                        match = re.search(r'\$?\s*([\d,]+(?:\.\d+)?)', text_content)
                        if match:
                            clean = clean_number(match.group(1))
                            if clean > 1000: # AUM should be large, filter out small numbers like dates/indices
                                net_assets = clean
                                break

        # Find Date
        # Usually "As at January 12, 2026"
        date_match = re.search(r'As at\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})', soup.get_text(), re.IGNORECASE)
        if date_match:
            date_obj = parse_date(date_match.group(1))

        return {
            'ticker': ticker,
            'net_assets': net_assets,
            'as_of_date': date_obj
        }

    except Exception as e:
        logger.error(f"Error scraping {ticker}: {e}")
        return None

def get_google_price(ticker):
    """
    Scrapes Google Finance for a specific contract price (e.g., 'NGH26')
    by checking the 'Futures chain' on the main NGW00 page.
    """
    url = "https://www.google.com/finance/quote/NGW00:NYMEX"
    try:
        response = requests.get(url, headers=get_headers(), timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        # Google Finance often uses dynamic classes, but the structure might contain the ticker text.
        # We look for the ticker (e.g., NGH26) and then find the price associated with it.
        # The text "NGH26" should be there.
        
        # Strategy: Find the text element equal to ticker
        # Then traverse to find the price (likely in a sibling or parent's sibling)
        
        # In the markdown view, we saw: "- [NGG26Feb 2026$3.39...]"
        # accessible via text search.
        
        # Let's search for the ticker in text
        # Regex or direct search
        
        # Note: The classes are obfuscated (e.g. "YMlKec") so structure traversal is risky if we rely on classes.
        # But we can assume the ticker and price are in the same container.
        
        # Let's try to find a row-like structure.
        # Or just find the string "{Ticker}" and look for the next "$" pattern.
        
        text = soup.get_text()
        # Pattern: Ticker ... $Price
        # e.g., NGH26 ... $2.86
        
        # Let's try to locate the specific element with the ticker
        ticker_el = soup.find(string=re.compile(rf"\b{ticker}\b"))
        if ticker_el:
            # Look at parent row
            # If it's a table row logic
            row = ticker_el.find_parent('li') # The markdown showed bullet points, maybe query returns list items <li>? 
            # Or <tr> if table.
            
            if not row:
                row = ticker_el.find_parent('tr') or ticker_el.find_parent('div')
            
            if row:
                row_text = row.get_text()
                # Extract anything looking like a price: $xx.xx
                # There might be multiple (price, change, etc). Usually first one is price.
                prices = re.findall(r'\$\d+\.?\d*', row_text)
                if prices:
                    return clean_number(prices[0])
        
        return 0.0

    except Exception as e:
        logger.error(f"Error scraping Google Finance for {ticker}: {e}")
        return 0.0

if __name__ == "__main__":
    # verification
    print("Testing ProShares BOIL...")
    print(get_proshares_data('BOIL'))
    print("\nTesting UNG...")
    print(get_ung_data())
    print("\nTesting BetaPro HNU...")
    print(get_betapro_data('HNU'))
    print("\nTesting Google Finance for NGH26...")
    print(get_google_price('NGH26'))
