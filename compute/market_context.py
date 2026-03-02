import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

def compute_put_call_ratio(options_chain_df):
    """
    total put volume / total call volume for the ticker.
    """
    if options_chain_df.empty or 'volume' not in options_chain_df.columns:
        return None
        
    puts = options_chain_df[options_chain_df['option_type'] == 'put']
    calls = options_chain_df[options_chain_df['option_type'] == 'call']
    
    put_vol = puts['volume'].sum()
    call_vol = calls['volume'].sum()
    
    if call_vol == 0:
        return None
        
    return put_vol / call_vol

def compute_cross_asset_correlations(price_dict, window=60):
    """
    Rolling correlation matrix between SPY, TLT, GLD, UUP.
    Returns the latest correlation values as a nested dict.
    price_dict: {'SPY': DataFrame, 'TLT': DataFrame, ...}
    """
    if not price_dict:
        return {}
        
    try:
        # Extract closing prices and align dates
        close_prices = {}
        for ticker, df in price_dict.items():
            if not df.empty and 'close' in df.columns:
                # keep track of closing price series
                close_prices[ticker] = df['close']
                
        if len(close_prices) < 2:
            return {}
            
        combined_df = pd.DataFrame(close_prices).dropna()
        
        if len(combined_df) < window:
            # Fallback to entire length if less than window
            window = len(combined_df)
            
        if window < 3:
            return {}
            
        # Log returns
        returns = np.log(combined_df / combined_df.shift(1)).dropna()
        
        # Calculate trailing correlation of returns over the window
        corr_matrix = returns.tail(window).corr()
        
        # Convert to nested dict
        return corr_matrix.to_dict()
    except Exception as e:
        logger.error(f"Failed to compute cross asset correlations: {e}")
        return {}

def compute_advance_decline(sector_ohlcv_dict):
    """
    Count how many sector ETFs had positive vs negative daily returns.
    sector_ohlcv_dict: {'XLF': DataFrame, 'XLE': DataFrame, ...}
    Returns ratios {"advancing": int, "declining": int, "ratio": float}
    """
    if not sector_ohlcv_dict:
        return {"advancing": 0, "declining": 0, "ratio": 1.0}
        
    advancing = 0
    declining = 0
    
    for ticker, df in sector_ohlcv_dict.items():
        if df.empty or len(df) < 2:
            continue
            
        # Get last 2 rows
        recent = df.tail(2)
        if len(recent) == 2:
            prev_close = recent.iloc[0]['close']
            curr_close = recent.iloc[1]['close']
            
            if curr_close > prev_close:
                advancing += 1
            elif curr_close < prev_close:
                declining += 1
                
    ratio = advancing / declining if declining > 0 else float(advancing) 
    # If both 0, returning 1.0 is a neutral default, but advancing typically means 0
    if declining == 0 and advancing == 0:
        ratio = 1.0
        
    return {
        "advancing": advancing,
        "declining": declining,
        "ratio": ratio
    }
