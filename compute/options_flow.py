"""
Feature 4: Max Pain / Open Interest Concentration

Calculates the max pain strike for SPY and QQQ from options chain data.
Max pain = the strike where total OI-weighted losses for option holders are minimized
(i.e., the strike where option writers profit most).
"""
import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

def compute_max_pain(chain_df):
    """
    Calculate the max pain strike from an options chain DataFrame.
    
    Max pain = the strike price at which the total dollar value of 
    outstanding options contracts (puts + calls) causes the greatest 
    loss to option holders.
    
    Returns dict: {
        'max_pain_strike': float,
        'oi_by_strike': list of dicts for charting
    }
    """
    if chain_df is None or chain_df.empty:
        return None
    
    try:
        # Use the nearest expiration for clearest signal
        expirations = sorted(chain_df['expiration'].unique())
        if not expirations:
            return None
        nearest_exp = expirations[0]
        
        near = chain_df[chain_df['expiration'] == nearest_exp].copy()
        
        calls = near[near['option_type'] == 'call']
        puts = near[near['option_type'] == 'put']
        
        all_strikes = sorted(near['strike'].unique())
        if len(all_strikes) < 3:
            return None
        
        # For each candidate settlement price (strike), calculate total pain
        # Pain for call holders = max(0, strike - settlement) * OI  (calls expire worthless below strike)
        # Wait — max pain is from the WRITER's perspective. 
        # At settlement price S:
        #   Call holder loss at strike K: max(0, K_purchase_cost - max(0, S - K))
        #   But simpler: total intrinsic value that must be paid out
        #   Call payout = sum over all call strikes K: max(0, S - K) * call_OI_at_K
        #   Put payout  = sum over all put strikes K:  max(0, K - S) * put_OI_at_K
        #   Max pain strike = S that minimizes total payout
        
        # Build OI lookup
        call_oi = {}
        for _, row in calls.iterrows():
            k = row['strike']
            oi = row.get('open_interest', 0) or 0
            call_oi[k] = call_oi.get(k, 0) + oi

        put_oi = {}
        for _, row in puts.iterrows():
            k = row['strike']
            oi = row.get('open_interest', 0) or 0
            put_oi[k] = put_oi.get(k, 0) + oi
        
        min_pain = float('inf')
        max_pain_strike = all_strikes[len(all_strikes) // 2]
        
        for settlement in all_strikes:
            total_pain = 0
            # Call pain: for each call strike K, if S > K, call holders get S-K per contract
            for k, oi in call_oi.items():
                if settlement > k:
                    total_pain += (settlement - k) * oi
            # Put pain: for each put strike K, if S < K, put holders get K-S per contract
            for k, oi in put_oi.items():
                if settlement < k:
                    total_pain += (k - settlement) * oi
            
            if total_pain < min_pain:
                min_pain = total_pain
                max_pain_strike = settlement
        
        # Build OI-by-strike data for the bar chart
        oi_by_strike = []
        for k in all_strikes:
            oi_by_strike.append({
                'strike': k,
                'call_oi': call_oi.get(k, 0),
                'put_oi': put_oi.get(k, 0)
            })
        
        return {
            'max_pain_strike': max_pain_strike,
            'expiration': nearest_exp,
            'oi_by_strike': oi_by_strike
        }
        
    except Exception as e:
        logger.warning(f"Max pain calculation failed: {e}")
        return None
