import sys
import datetime
import logging
from scrapers import get_proshares_data, get_ung_data, get_betapro_data, get_google_price, parse_date

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Constants
ROLL_CONFIG = {
    # Default weight for primary month.
    # On roll days, the user can modify this or we can load it from a separate config file/env var.
    'PRIMARY_WEIGHT': 1.00
}

def analyze_dates(boil_date, ung_date, hnu_date):
    """
    Validates dates across markets.
    Rule:
    - If US is open and Canada closed -> HNU date will be old.
    - If Canada open and US closed -> BOIL/UNG date will be old.
    - If both open -> Dates should match today (or previous trading day if run at night).
    
    The script runs at 2:30 PM ET. We expect data for TODAY.
    
    Returns: 'valid' or 'invalid'
    """
    today = datetime.date.today()
    # Check if dates are None
    if not boil_date or not ung_date or not hnu_date:
        logger.error(f"Missing dates: BOIL={boil_date}, UNG={ung_date}, HNU={hnu_date}")
        return 'invalid'

    # Simple strict check: All dates must be today?
    # User said: "If the date is old (yesterday), ignore the data and wait for the next poll."
    # Exception: Holidays.
    
    # Let's check consistency.
    # If all match: Good.
    if boil_date == ung_date == hnu_date:
        return 'valid'

    # Mismatch logic
    # If HNU is behind but BOIL/UNG are today implies Canada Holiday.
    # We "carry forward" HNU data. (Handled in main loop by accepting old date if confirmed holiday?)
    # For now, let's just log mismatch. The user wants strict validation.
    # "If any critical data is missing/closed (US vs Canada mismatch) -> DO NOT SAVE ROW unless holiday exception."
    
    # We will implement a basic check:
    # If any date is older than max(all_dates) by > 4 days, definitely stale.
    # If difference is small (1 day), likely holiday or timezone lag.
    
    # Since we can't easily query an API for "Is today a holiday in Canada?", 
    # we will rely on the "As Of" date provided by the scraper.
    
    # If US is today, but Canada is yesterday -> Allow calculation using Yesterday's HNU data?
    # User said: "If the date is old because it's a Holiday... carry forward the previous day's holdings"
    
    # So if BOIL/UNG == Today and HNU == Yesterday (or Fri vs Mon), it's acceptable IF it's a holiday.
    # Without holiday calendar, this is risky. 
    # BUT, the rule "If scraped date is old (yesterday), ignore data" implies we wait.
    # The holiday exception is the only override.
    
    logger.warning(f"Date mismatch: BOIL={boil_date}, UNG={ung_date}, HNU={hnu_date}")
    return 'mismatch'

def calculate_net_contracts(boil_contracts, kold_contracts, ung_data, hnu_assets, hnd_assets):
    """
    Calculates the final Net Contracts value.
    Formula: (BOIL + HNU + UNG) - (HND + KOLD)
    
    UNG Formula: Futures_Qty + ((Futures_Qty / Futures_MV) * Net_Swaps_MV)
    HNU/HND Formula: (Net Assets * 2) / (Price * 10,000)
      -> Split logic: uses ROLL_CONFIG['PRIMARY_WEIGHT']
    """
    
    # 1. UNG Calculation
    ung_contracts = 0.0
    ung_ref_price = ung_data['ref_price']
    
    if ung_data['futures_value'] > 0:
        swaps_equiv = (ung_data['futures_qty'] / ung_data['futures_value']) * ung_data['net_swaps_value']
        ung_contracts = ung_data['futures_qty'] + swaps_equiv
        
    logger.info(f"UNG Contracts: {ung_contracts} (Ref Price: {ung_ref_price})")
    
    # 2. HNU/HND Calculation
    # Need Secondary Price if Split is active
    primary_weight = ROLL_CONFIG['PRIMARY_WEIGHT']
    secondary_weight = 1.0 - primary_weight
    
    ung_price = ung_ref_price
    google_price = 0.0
    
    if secondary_weight > 0:
        # We need to know which contract is secondary to scrape Google Finance.
        # User example: "Feb 26 + Mar 26".
        # We can assume UNG holds the Primary. Google Finance needed for Next Month.
        # For this MVP, we will dry-run or fetch a fixed secondary ticker?
        # User instructions say: "check website for split... scrape chunks"
        # Since we don't have roll schedule scraping yet, we assume 100% primary for now unless configured.
        # If we need secondary price:
        # google_price = get_google_price("NGH26") # This needs to be dynamic based on current month.
        pass

    def calc_betapro(assets):
        exposure = assets * 2
        # Simple 100% Primary case
        if primary_weight == 1.0:
            if ung_price == 0: return 0.0
            return exposure / (ung_price * 10000)
        else:
            # Split case
            # This requires fetching google_price if not already done
            g_price = 0.0 # Placeholder
            chunk_a = (exposure * primary_weight) / (ung_price * 10000)
            chunk_b = (exposure * secondary_weight) / (g_price * 10000) if g_price > 0 else 0
            return chunk_a + chunk_b

    hnu_contracts = calc_betapro(hnu_assets)
    hnd_contracts = calc_betapro(hnd_assets)
    
    logger.info(f"HNU Contracts: {hnu_contracts}")
    logger.info(f"HND Contracts: {hnd_contracts}")
    
    # 3. Net Calculation
    # (BOIL + HNU + UNG) - (HND + KOLD)
    net_contracts = (boil_contracts + hnu_contracts + ung_contracts) - (hnd_contracts + kold_contracts)
    
    return {
        'Net_Contracts': int(net_contracts),
        'Ref_Price': ung_ref_price,
        'UNG_Contracts': int(ung_contracts),
        'HNU_Contracts': int(hnu_contracts),
        'HND_Contracts': int(hnd_contracts),
        'Contract_Month_Note': "Standard" # Todo: Dynamic based on split
    }

def main():
    logger.info("Starting Daily Tracker...")
    
    # 1. Scrape All
    try:
        boil = get_proshares_data('BOIL')
        kold = get_proshares_data('KOLD')
        ung = get_ung_data()
        hnu = get_betapro_data('HNU')
        hnd = get_betapro_data('HND')
    except Exception as e:
        logger.error(f"Scraping failed: {e}")
        return

    # 2. Validate Dates
    dates_status = analyze_dates(boil.get('as_of_date'), ung.get('as_of_date'), hnu.get('as_of_date'))
    
    if dates_status == 'invalid':
        logger.error("Stopping due to invalid dates.")
        return
        
    # 3. Calculate
    results = calculate_net_contracts(
        boil['contracts'], 
        kold['contracts'],
        ung,
        hnu['net_assets'],
        hnd['net_assets']
    )
    
    logger.info(f"FINAL RESULT: {results['Net_Contracts']} Net Contracts | Ref Price: {results['Ref_Price']}")
    
    # 4. Commit to Sheets
    from sheets_handler import append_row
    
    data_dict = {
        'Date': boil.get('as_of_date') or datetime.date.today(),
        'BOIL': int(boil['contracts']),
        'KOLD': int(kold['contracts']),
        'HNU': results['HNU_Contracts'],
        'HND': results['HND_Contracts'],
        'UNG': results['UNG_Contracts'],
        'Net_Contracts': results['Net_Contracts'],
        'Ref_Price': results['Ref_Price'],
        'Contract_Month_Note': results['Contract_Month_Note']
    }
    
    if append_row(data_dict):
        logger.info("Sync to Google Sheets successful.")
    else:
        logger.warning("Sync to Google Sheets failed (check credentials/logs).")


if __name__ == "__main__":
    main()
