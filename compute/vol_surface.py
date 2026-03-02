import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

def build_skew(options_chain_df, current_price=None):
    """
    For a given expiration, compute IV across strikes.
    Returns DataFrame with strike, IV, type, and approximate moneyness.
    Expects input dataframe to already be filtered for a single expiration.
    """
    if options_chain_df.empty:
        return pd.DataFrame()
        
    df = options_chain_df[['strike', 'implied_volatility', 'option_type']].copy()
    df = df.dropna(subset=['implied_volatility'])
    
    if current_price is not None:
        # Simple moneyness = Strike / Spot
        df['moneyness'] = df['strike'] / current_price
    
    return df

def compute_skew_metric(skew_df, current_price):
    """
    Approximate 25-delta put IV minus 25-delta call IV.
    Instead of calculating exact Black-Scholes delta, we approximate 
    by picking Out-Of-The-Money options at a fixed distance (e.g., 5-10% OTM).
    """
    if skew_df.empty or current_price is None or current_price <= 0:
        return None
        
    # We want OTM Put (strike < spot) and OTM Call (strike > spot)
    puts = skew_df[skew_df['option_type'] == 'put'].copy()
    calls = skew_df[skew_df['option_type'] == 'call'].copy()
    
    # Target strikes around 10% OTM (Moneyness 0.9 for puts, 1.1 for calls)
    target_put_strike = current_price * 0.90
    target_call_strike = current_price * 1.10
    
    if puts.empty or calls.empty:
        return None
        
    # Find closest strikes
    closest_put = puts.iloc[(puts['strike'] - target_put_strike).abs().argsort()[:1]]
    closest_call = calls.iloc[(calls['strike'] - target_call_strike).abs().argsort()[:1]]
    
    if closest_put.empty or closest_call.empty:
        return None
        
    put_iv = closest_put['implied_volatility'].values[0]
    call_iv = closest_call['implied_volatility'].values[0]
    
    # Skew metric > 0 means puts are more expensive than calls (downside fear)
    return put_iv - call_iv


# =====================================================================
# Feature 7: Greeks Snapshot (Aggregate Gamma & Delta Exposure)
# =====================================================================
def compute_aggregate_greeks(chain_df, current_price, risk_free_rate=0.05):
    """
    Compute aggregate delta and gamma exposure across the options chain.
    Uses py_vollib for Black-Scholes greeks computation.
    
    Returns dict: {
        'net_delta': float,
        'net_gamma': float,
        'call_delta': float,
        'put_delta': float,
        'call_gamma': float,
        'put_gamma': float
    }
    """
    if chain_df is None or chain_df.empty or current_price is None:
        return None
    
    try:
        from py_vollib.black_scholes.greeks.analytical import delta as bs_delta
        from py_vollib.black_scholes.greeks.analytical import gamma as bs_gamma
    except ImportError:
        logger.warning("py_vollib not available. Greeks computation skipped.")
        return None
    
    try:
        total_call_delta = 0.0
        total_put_delta = 0.0
        total_call_gamma = 0.0
        total_put_gamma = 0.0
        
        # Use nearest expiration for clearest picture
        expirations = sorted(chain_df['expiration'].unique())
        if not expirations:
            return None
        
        near = chain_df[chain_df['expiration'] == expirations[0]].copy()
        
        exp_date = pd.to_datetime(expirations[0])
        today = pd.Timestamp.now().normalize()
        dte = max(1, (exp_date - today).days)
        t = dte / 365.0  # Time to expiration in years
        
        for _, row in near.iterrows():
            strike = row['strike']
            iv = row.get('implied_volatility', 0)
            oi = row.get('open_interest', 0) or 0
            opt_type = row.get('option_type', 'call')
            
            if iv <= 0 or iv > 5.0 or oi <= 0:  # Skip garbage data
                continue
            
            flag = 'c' if opt_type == 'call' else 'p'
            
            try:
                d = bs_delta(flag, current_price, strike, t, risk_free_rate, iv)
                g = bs_gamma(flag, current_price, strike, t, risk_free_rate, iv)
                
                # Weight by OI (each contract = 100 shares)
                weighted_delta = d * oi * 100
                weighted_gamma = g * oi * 100
                
                if opt_type == 'call':
                    total_call_delta += weighted_delta
                    total_call_gamma += weighted_gamma
                else:
                    total_put_delta += weighted_delta
                    total_put_gamma += weighted_gamma
            except Exception:
                continue
        
        return {
            'net_delta': round(total_call_delta + total_put_delta, 0),
            'net_gamma': round(total_call_gamma + total_put_gamma, 0),
            'call_delta': round(total_call_delta, 0),
            'put_delta': round(total_put_delta, 0),
            'call_gamma': round(total_call_gamma, 0),
            'put_gamma': round(total_put_gamma, 0)
        }
        
    except Exception as e:
        logger.warning(f"Greeks computation failed: {e}")
        return None

