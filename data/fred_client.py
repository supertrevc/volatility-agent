import logging
from fredapi import Fred
import os
import sys

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

logger = logging.getLogger(__name__)

def get_fred_client():
    """Initialize and return the FRED API client if key is available."""
    api_key = config.FRED_API_KEY
    if not api_key:
        logger.warning("FRED_API_KEY not set. Macro data fetching will be skipped.")
        return None
    try:
        return Fred(api_key=api_key)
    except Exception as e:
        logger.error(f"Failed to initialize FRED client: {e}")
        return None

def fetch_treasury_yields():
    """
    Fetch DGS2, DGS10, DGS30 (2Y, 10Y, 30Y Treasury yields).
    Returns a dict mapping metric_name to latest value.
    """
    fred = get_fred_client()
    if not fred:
        return {}
        
    metrics = {
        'DGS2': '2-Year Treasury',
        'DGS10': '10-Year Treasury',
        'DGS30': '30-Year Treasury'
    }
    
    results = {}
    
    for symbol, _ in metrics.items():
        try:
            # Fetch last 5 observations to ensure we get a recent valid one 
            # (FRED sometimes has NaNs for holidays)
            series = fred.get_series(symbol, limit=5, sort_order='desc')
            
            # Drop NaNs and get the most recent
            series = series.dropna()
            
            if not series.empty:
                results[symbol] = float(series.iloc[0])
            else:
                logger.warning(f"No valid recent data found for FRED series {symbol}")
                
        except Exception as e:
            logger.error(f"Error fetching {symbol} from FRED: {e}")
            
    return results

def fetch_fed_funds_rate():
    """
    Fetch FEDFUNDS (Effective Federal Funds Rate).
    Returns a dict mapping metric_name to latest value.
    """
    fred = get_fred_client()
    if not fred:
        return {}
        
    try:
        series = fred.get_series('FEDFUNDS', limit=5, sort_order='desc')
        series = series.dropna()
        
        if not series.empty:
            return {'FEDFUNDS': float(series.iloc[0])}
            
    except Exception as e:
        logger.error(f"Error fetching FEDFUNDS from FRED: {e}")
        
    return {}
    
def fetch_all_macro():
    """Wrapper to fetch all configured macro metrics at once."""
    results = {}
    results.update(fetch_treasury_yields())
    results.update(fetch_fed_funds_rate())
    return results
