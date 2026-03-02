import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

def iv_rank(current_iv, iv_history):
    """
    (current - min) / (max - min) * 100
    over the lookback period.
    """
    if iv_history is None or iv_history.empty:
        return None
        
    iv_min = iv_history.min()
    iv_max = iv_history.max()
    
    if iv_max == iv_min:
        return 50.0 # flat
        
    rank = ((current_iv - iv_min) / (iv_max - iv_min)) * 100.0
    return max(0.0, min(100.0, rank)) # Clamp to 0-100

def iv_percentile(current_iv, iv_history):
    """
    Percentage of days in lookback where IV was below current.
    """
    if iv_history is None or iv_history.empty:
        return None
        
    days_below = (iv_history < current_iv).sum()
    total_days = len(iv_history)
    
    if total_days == 0:
        return None
        
    return (days_below / total_days) * 100.0

def rv_iv_spread(realized_vol, implied_vol):
    """
    Simple difference (realized - implied)
    However, industry standard is often IV - RV. The prompt specifies: 
    "positive means IV is rich (overpriced options)"
    which means spread = implied_vol - realized_vol.
    Wait, let's look at prompt again:
    "rv_iv_spread(realized_vol, implied_vol) — simple difference; positive means IV is rich" 
    So spread = implied_vol - realized_vol.
    """
    if realized_vol is None or implied_vol is None:
        return None
    return implied_vol - realized_vol

def compute_iv_metrics(ticker, current_iv, iv_history_series, current_rv=None):
    """
    Returns dict with iv_rank, iv_percentile, rv_iv_spread for the ticker.
    """
    metrics = {
        "iv_rank": None,
        "iv_percentile": None,
        "rv_iv_spread": None
    }
    
    if current_iv is None:
        logger.warning(f"current_iv is None for {ticker}. Cannot compute IV metrics.")
        return metrics
        
    metrics['iv_rank'] = iv_rank(current_iv, iv_history_series)
    metrics['iv_percentile'] = iv_percentile(current_iv, iv_history_series)
    
    if current_rv is not None:
        metrics['rv_iv_spread'] = rv_iv_spread(current_rv, current_iv)
        
    return metrics


# =====================================================================
# Feature 1: Expected Move vs Actual Move
# =====================================================================
def compute_expected_move(chain_df, price_df, current_price):
    """
    Calculate options-implied expected move from the nearest-expiry ATM straddle
    with valid quotes, and compare to the actual realized move over the equivalent period.
    Skips expirations with zero bid/ask (common on weekends/off-hours).
    
    Returns dict: {
        'expected_move_pct': float,  # straddle-implied ±% move
        'actual_move_pct': float,    # realized move over same lookback
        'overpriced': bool           # True if expected > actual
    }
    """
    if chain_df is None or chain_df.empty or current_price is None or current_price <= 0:
        return None

    try:
        expirations = sorted(chain_df['expiration'].unique())
        if not expirations:
            return None
        
        # Try each expiration until we find one with valid ATM straddle quotes
        straddle_price = None
        dte = None
        
        for exp in expirations:
            near_chain = chain_df[chain_df['expiration'] == exp]
            
            strikes = near_chain['strike'].unique()
            if len(strikes) == 0:
                continue
            atm_strike = min(strikes, key=lambda s: abs(s - current_price))
            
            atm_call = near_chain[(near_chain['strike'] == atm_strike) & (near_chain['option_type'] == 'call')]
            atm_put  = near_chain[(near_chain['strike'] == atm_strike) & (near_chain['option_type'] == 'put')]
            
            if atm_call.empty or atm_put.empty:
                continue
            
            # Get mid prices — skip if bid AND ask are both 0
            call_bid, call_ask = atm_call['bid'].iloc[0], atm_call['ask'].iloc[0]
            put_bid, put_ask = atm_put['bid'].iloc[0], atm_put['ask'].iloc[0]
            
            call_mid = (call_bid + call_ask) / 2.0 if (call_bid > 0 or call_ask > 0) else 0
            put_mid = (put_bid + put_ask) / 2.0 if (put_bid > 0 or put_ask > 0) else 0
            
            candidate = call_mid + put_mid
            
            # Validate: straddle should be meaningful (> 0.1% of spot)
            if candidate > 0 and (candidate / current_price) > 0.001:
                exp_date = pd.to_datetime(exp)
                today = pd.Timestamp.now().normalize()
                candidate_dte = max(1, np.busday_count(today.date(), exp_date.date()))
                # Skip expirations too far out (>30 DTE not meaningful for daily reports)
                if candidate_dte > 30:
                    continue
                straddle_price = candidate
                dte = candidate_dte
                break
        
        if straddle_price is None or dte is None:
            return None
        
        expected_move_pct = (straddle_price / current_price) * 100.0
        
        actual_move_pct = None
        if len(price_df) > dte:
            past_price = price_df['close'].iloc[-(dte + 1)]
            actual_move_pct = abs((current_price - past_price) / past_price) * 100.0
        
        return {
            'expected_move_pct': round(expected_move_pct, 2),
            'actual_move_pct': round(actual_move_pct, 2) if actual_move_pct is not None else None,
            'dte': dte,
            'overpriced': expected_move_pct > actual_move_pct if actual_move_pct is not None else None
        }
    except Exception as e:
        logger.warning(f"Expected move calculation failed: {e}")
        return None


# =====================================================================
# Feature 2: Per-Ticker IV Term Structure
# =====================================================================
def compute_iv_term_structure(chain_df):
    """
    Groups options chain by expiration date and computes average IV per expiry.
    
    Returns list of dicts: [{'expiration': '2024-03-15', 'avg_iv': 0.22, 'call_iv': 0.21, 'put_iv': 0.23}, ...]
    """
    if chain_df is None or chain_df.empty:
        return []

    try:
        if 'implied_volatility' not in chain_df.columns or 'expiration' not in chain_df.columns:
            return []
            
        result = []
        for exp, grp in chain_df.groupby('expiration'):
            avg_iv = grp['implied_volatility'].mean()
            call_iv = grp[grp['option_type'] == 'call']['implied_volatility'].mean()
            put_iv = grp[grp['option_type'] == 'put']['implied_volatility'].mean()
            
            result.append({
                'expiration': str(exp),
                'avg_iv': round(avg_iv * 100, 2) if not np.isnan(avg_iv) else None,
                'call_iv': round(call_iv * 100, 2) if not np.isnan(call_iv) else None,
                'put_iv': round(put_iv * 100, 2) if not np.isnan(put_iv) else None
            })
        
        return sorted(result, key=lambda x: x['expiration'])
    except Exception as e:
        logger.warning(f"IV term structure computation failed: {e}")
        return []


# =====================================================================
# Feature 5: Volatility Risk Premium Time Series
# =====================================================================
def compute_vrp_timeseries(ticker, db_module, lookback=60):
    """
    Computes a rolling RV-IV spread (VRP) from stored historical data.
    Returns list of dicts: [{'date': '2024-01-15', 'rv': 14.2, 'iv': 18.5, 'vrp': 4.3}, ...]
    
    Note: Only useful after multiple daily runs have accumulated data.
    """
    try:
        conn = db_module.get_connection()
        
        query = """
            SELECT date, metric_name, value 
            FROM computed_metrics 
            WHERE ticker = ? AND metric_name IN ('implied_volatility', 'rv_20d_cc')
            ORDER BY date DESC LIMIT ?
        """
        
        df = pd.read_sql_query(query, conn, params=[ticker, lookback * 2])
        conn.close()
        
        if df.empty:
            return []
        
        # Pivot to get IV and RV side by side
        pivot = df.pivot_table(index='date', columns='metric_name', values='value', aggfunc='first')
        
        result = []
        for date, row in pivot.iterrows():
            iv_val = row.get('implied_volatility')
            rv_val = row.get('rv_20d_cc')
            
            if iv_val is not None and rv_val is not None:
                rv_pct = rv_val * 100.0 if rv_val < 1 else rv_val  # Handle both decimal and pct
                vrp = iv_val - rv_pct
                result.append({
                    'date': str(date),
                    'rv': round(rv_pct, 2),
                    'iv': round(iv_val, 2),
                    'vrp': round(vrp, 2)
                })
        
        return sorted(result, key=lambda x: x['date'])
    except Exception as e:
        logger.warning(f"VRP timeseries computation failed: {e}")
        return []

