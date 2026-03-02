import urllib.request
import csv
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

def fetch_vix_term_structure_cboe():
    """
    Fetch VIX term structure directly from CBOE public CSVs as a fallback.
    CBOE provides index history via a unified URL structure.
    
    Returns:
        dict: Mapping of symbol to latest close price.
              Format: {'^VIX': 15.0, '^VIX9D': 14.5, '^VIX3M': 16.0, ...}
    """
    logger.info("Attempting to fetch VIX term structure from CBOE fallback...")
    
    # CBOE daily history URLs for volatility indices
    urls = {
        '^VIX': "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
        '^VIX9D': "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX9D_History.csv",
        '^VIX3M': "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv",
        '^VIX6M': "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX6M_History.csv",
        '^VIX1Y': "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX1Y_History.csv"
    }
    
    results = {}
    
    # Custom headers to bypass simple blocking
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    for symbol, url in urls.items():
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as response:
                content = response.read().decode('utf-8')
                
                # CBOE CSVs have headers like "Date,Open,High,Low,Close"
                # The data is chronological, so we read all and take the last row
                lines = [line for line in content.split('\\n') if line.strip()]
                
                if len(lines) > 1:
                    reader = csv.reader(lines)
                    headers_row = next(reader)
                    
                    # Some files use "Trade Date", some use "Date"
                    # Find close index
                    try:
                        close_idx = headers_row.index('CLOSE')
                    except ValueError:
                        try:
                            close_idx = headers_row.index('Close')
                        except ValueError:
                            logger.warning(f"Could not find Close column in CBOE data for {symbol}")
                            continue

                    last_row = None
                    for row in reader:
                        if len(row) > close_idx:
                            last_row = row
                            
                    if last_row:
                        try:
                            # Safely convert to float
                            results[symbol] = float(last_row[close_idx])
                        except ValueError:
                            logger.warning(f"Failed to parse close price for {symbol}")
        except Exception as e:
            logger.warning(f"CBOE fetch failed for {symbol}: {e}")
            
    if not results:
        logger.warning("CBOE fallback failed to return any data.")
        
    return results
