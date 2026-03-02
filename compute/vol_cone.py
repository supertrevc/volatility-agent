import pandas as pd
import numpy as np
import logging

from compute.realized_vol import close_to_close_vol

logger = logging.getLogger(__name__)

def build_vol_cone(ohlcv_df, windows, percentiles=[10, 25, 50, 75, 90]):
    """
    Compute realized vol over the full history, then calculate specified bounds.
    Returns a DataFrame with columns: window, p10, p25, p50, p75, p90, current.
    """
    if ohlcv_df.empty:
        return pd.DataFrame()
        
    close_p = ohlcv_df['close']
    
    cone_data = []
    
    for w in windows:
        if len(close_p) < w:
            continue
            
        # compute trailing RV for the entire history
        hist_rv = close_to_close_vol(close_p, w).dropna()
        
        if hist_rv.empty:
            continue
            
        # Current is the most recent
        current_rv = hist_rv.iloc[-1]
        
        # Calculate percentiles over history
        p_vals = np.percentile(hist_rv, percentiles)
        
        row = {
            'window': w,
            'current': float(current_rv),
        }
        
        # Map percentiles dynamically
        for p, val in zip(percentiles, p_vals):
            row[f'p{p}'] = float(val)
            
        cone_data.append(row)
        
    df = pd.DataFrame(cone_data)
    if not df.empty:
        df = df.set_index('window')
        
    return df
