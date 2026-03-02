import numpy as np
import pandas as pd

TRADING_DAYS = 252

def close_to_close_vol(prices, window):
    """
    Annualized standard deviation of log returns.
    """
    log_returns = np.log(prices / prices.shift(1))
    # Rolling standard deviation annualized
    res = log_returns.rolling(window=window).std() * np.sqrt(TRADING_DAYS)
    return res

def parkinson_vol(high, low, window):
    """
    Parkinson estimator using high/low range.
    Uses continuous price extremes to estimate volatility.
    """
    term_1 = 1.0 / (4.0 * np.log(2.0))
    rs = np.log(high / low) ** 2
    res = np.sqrt(term_1 * rs.rolling(window=window).mean()) * np.sqrt(TRADING_DAYS)
    return res

def garman_klass_vol(open, high, low, close, window):
    """
    Garman-Klass estimator.
    """
    term_1 = 0.5 * np.log(high / low) ** 2
    term_2 = (2.0 * np.log(2.0) - 1.0) * np.log(close / open) ** 2
    
    rs = term_1 - term_2
    res = np.sqrt(rs.rolling(window=window).mean()) * np.sqrt(TRADING_DAYS)
    return res

def yang_zhang_vol(open, high, low, close, window):
    """
    Yang-Zhang estimator.
    Most accurate for daily data with overnight jumps.
    Combines overnight vol, open-to-close vol, and Rogers-Satchell vol.
    """
    log_ho = np.log(high / open)
    log_lo = np.log(low / open)
    log_co = np.log(close / open)
    
    log_oc = np.log(open / close.shift(1))
    log_oc_sq = log_oc ** 2
    
    log_cc = np.log(close / close.shift(1))
    log_cc_sq = log_cc ** 2
    
    rs = log_ho * (log_ho - log_co) + log_lo * (log_lo - log_co)
    
    close_vol = log_cc_sq.rolling(window=window).mean()
    open_vol = log_oc_sq.rolling(window=window).mean()
    rs_vol = rs.rolling(window=window).mean()
    
    k = 0.34 / (1.34 + (window + 1.0) / (window - 1.0))
    result = np.sqrt(open_vol + k * close_vol + (1.0 - k) * rs_vol) * np.sqrt(TRADING_DAYS)
    return result

def compute_all_rv(ohlcv_df, windows):
    """
    Runs all four estimators across all windows.
    Returns:
    {
        10: {"cc": 0.15, "parkinson": 0.14, "gk": 0.145, "yz": 0.155},
        20: {...}
    }
    """
    if ohlcv_df.empty or len(ohlcv_df) < max(windows):
        return {}
        
    results = {}
    
    open_p = ohlcv_df['open']
    high_p = ohlcv_df['high']
    low_p = ohlcv_df['low']
    close_p = ohlcv_df['close']
    
    for w in windows:
        if len(ohlcv_df) < w:
            continue
            
        cc_vol = close_to_close_vol(close_p, w).iloc[-1]
        park_vol = parkinson_vol(high_p, low_p, w).iloc[-1]
        gk_vol = garman_klass_vol(open_p, high_p, low_p, close_p, w).iloc[-1]
        yz_vol = yang_zhang_vol(open_p, high_p, low_p, close_p, w).iloc[-1]
        
        results[w] = {
            "cc": float(cc_vol) if pd.notna(cc_vol) else None,
            "parkinson": float(park_vol) if pd.notna(park_vol) else None,
            "gk": float(gk_vol) if pd.notna(gk_vol) else None,
            "yz": float(yz_vol) if pd.notna(yz_vol) else None
        }
        
    return results

if __name__ == "__main__":
    # Test
    np.random.seed(42)
    prices = 100 * np.exp(np.cumsum(np.random.normal(0, 0.01, 100)))
    df = pd.DataFrame({
        'open': prices * 0.99,
        'high': prices * 1.02,
        'low': prices * 0.98,
        'close': prices
    })
    
    res = compute_all_rv(df, [10, 20])
    print(res)
