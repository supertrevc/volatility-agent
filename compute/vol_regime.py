import numpy as np
import pandas as pd
import logging
import warnings
from arch import arch_model
import sys
import os

# Suppress arch model warnings
warnings.filterwarnings('ignore', category=FutureWarning)

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

logger = logging.getLogger(__name__)

def fit_garch(returns):
    """
    Fit GARCH(1,1) using the arch library. 
    Return conditional variance forecast (1-day and 5-day ahead).
    """
    # Requires returns as percentages usually
    # e.g. 1% return = 1.0, not 0.01 for better optimization
    ret_pct = returns.dropna() * 100.0 
    
    if len(ret_pct) < 100:
        logger.warning("Not enough data to fit GARCH (need >= 100 points)")
        return None, None
        
    try:
        # Rescale=False because we already multiplied by 100
        am = arch_model(ret_pct, vol='Garch', p=1, q=1, rescale=False)
        res = am.fit(disp='off')
        
        forecast = res.forecast(horizon=5)
        # Variance is in pct^2, so sqrt gives std dev in pct, divide by 100
        var_forecasts = forecast.variance.iloc[-1].values
        
        # Annualize
        day1_vol = np.sqrt(var_forecasts[0]) * np.sqrt(252) / 100.0
        day5_vol = np.sqrt(var_forecasts[4]) * np.sqrt(252) / 100.0
        
        return day1_vol, day5_vol
    except Exception as e:
        logger.warning(f"GARCH fitting failed: {e}")
        return None, None

def compute_ewma(returns, span=20):
    """
    Exponentially weighted moving average volatility.
    """
    # Annualized Ewma standard deviation
    ewma_var = returns.ewm(span=span).var()
    ewma_vol = np.sqrt(ewma_var) * np.sqrt(252)
    return ewma_vol

def compute_hurst(prices, max_lag=100):
    """
    Hurst exponent via rescaled range (R/S) analysis.
    Values: <0.5 = mean-reverting, 0.5 = random walk, >0.5 = trending.
    """
    # Simplified Hurst exponent calculation
    try:
        ts = prices.values
        if len(ts) < max_lag:
            max_lag = len(ts) // 2
            
        if max_lag < 10:
            return None
            
        lags = range(2, max_lag)
        tau = [np.sqrt(np.std(np.subtract(ts[lag:], ts[:-lag]))) for lag in lags]
        
        # Filter out zero standard deviations to avoid log(0)
        valid = [(lag, t) for lag, t in zip(lags, tau) if t > 0]
        if not valid:
            return None
            
        valid_lags, valid_tau = zip(*valid)
        
        poly = np.polyfit(np.log(valid_lags), np.log(valid_tau), 1)
        
        # Return the Hurst exponent (slope of the log-log plot)
        return poly[0] * 2.0 
    except Exception as e:
        logger.warning(f"Failed to compute Hurst exponent: {e}")
        return None

def classify_regime(vix_level, hurst, garch_forecast, ewma):
    """
    Rule-based classification into: "low_vol", "elevated", "high_vol", "extreme", 
    "transitioning_up", "transitioning_down".
    """
    # Base regime by VIX
    baseline = "low_vol"
    if vix_level >= config.VOL_REGIME_EXTREME:
        baseline = "extreme"
    elif vix_level >= config.VOL_REGIME_HIGH:
        baseline = "high_vol"
    elif vix_level >= config.VOL_REGIME_ELEVATED:
        baseline = "elevated"
        
    # If we don't have trend data, just return the baseline
    if hurst is None or ewma is None or ewma.empty:
        return baseline
        
    # Check trend
    # Recent ewma vs older ewma (e.g. 5d vs 20d)
    current_ewma = ewma.iloc[-1]
    older_ewma = ewma.iloc[-5] if len(ewma) >= 5 else current_ewma
    
    trending = hurst > 0.55
    mean_reverting = hurst < 0.45
    
    if trending and current_ewma > older_ewma and vix_level < config.VOL_REGIME_HIGH:
        return "transitioning_up"
    elif trending and current_ewma < older_ewma and vix_level > config.VOL_REGIME_ELEVATED:
        return "transitioning_down"
        
    return baseline


# =====================================================================
# Feature 6: Regime Duration & Transition History
# =====================================================================
def get_regime_history(db_module):
    """
    Query past computed_metrics for stored regime values.
    Returns:
    {
        'current_regime': str,
        'consecutive_days': int,
        'last_transitions': [{'date': str, 'from': str, 'to': str}, ...]  (last 5)
    }
    """
    try:
        conn = db_module.get_connection()
        
        query = """
            SELECT DISTINCT date, value as regime
            FROM computed_metrics 
            WHERE ticker = 'SPY' AND metric_name = 'regime'
            ORDER BY date DESC LIMIT 90
        """
        
        import pandas as pd
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        if df.empty:
            return {
                'current_regime': 'unknown',
                'consecutive_days': 0,
                'last_transitions': []
            }
        
        # Current regime is the most recent entry
        current_regime = df.iloc[0]['regime']
        
        # Count consecutive days
        consecutive = 0
        for _, row in df.iterrows():
            if row['regime'] == current_regime:
                consecutive += 1
            else:
                break
        
        # Find transitions (where regime changed from one day to the next)
        transitions = []
        for i in range(len(df) - 1):
            curr = df.iloc[i]['regime']
            prev = df.iloc[i + 1]['regime']
            if curr != prev:
                transitions.append({
                    'date': df.iloc[i]['date'],
                    'from': prev,
                    'to': curr
                })
                if len(transitions) >= 5:
                    break
        
        return {
            'current_regime': current_regime,
            'consecutive_days': consecutive,
            'last_transitions': transitions
        }
        
    except Exception as e:
        logger.warning(f"Regime history query failed: {e}")
        return {
            'current_regime': 'unknown',
            'consecutive_days': 0,
            'last_transitions': []
        }

