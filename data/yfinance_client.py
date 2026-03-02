import yfinance as yf
import pandas as pd
import numpy as np
import logging
import time
from datetime import datetime, timedelta
import sys
import os

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

logger = logging.getLogger(__name__)

def _staleness_check(ticker, df):
    """Log a warning if the most recent data is older than 2 trading days."""
    if df.empty:
        return
        
    latest_date = df.index[-1]
    if isinstance(latest_date, str):
        latest_date = pd.to_datetime(latest_date)
        
    # Simple check against current date (not accounting for weekends perfectly, 
    # but 2 trading days is ~ 4 calendar days max over weekend)
    now = pd.Timestamp.now(tz=latest_date.tz) if latest_date.tz else pd.Timestamp.now()
    days_diff = (now - latest_date).days
    
    if days_diff > 4:  # roughly 2-3 trading days max
        logger.warning(f"STALE DATA WARNING: Last data point for {ticker} is {days_diff} days old ({latest_date.strftime('%Y-%m-%d')})")


def fetch_ohlcv(ticker, period="1y"):
    """
    Fetch OHLCV data using yfinance.
    Implements retry logic with exponential backoff.
    """
    max_retries = 3
    base_delay = 2
    
    for attempt in range(max_retries):
        try:
            logger.info(f"Fetching OHLCV for {ticker} (Period: {period})")
            ytkr = yf.Ticker(ticker)
            df = ytkr.history(period=period, auto_adjust=False) # Keep adj close separate
            
            if df.empty:
                logger.warning(f"Returned empty dataframe for {ticker}")
                return df
                
            # Rename columns to match schema natively 
            # yf returns: Open, High, Low, Close, Adj Close, Volume, Dividends, Stock Splits
            
            # Use lower casing for consistency with sqlite schema
            df.index.name = 'date'
            rename_map = {
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Adj Close': 'adj_close',
                'Volume': 'volume'
            }
            df = df.rename(columns=rename_map)
            
            # Simple adjusted close approximation if 'adj_close' missing
            if 'adj_close' not in df.columns:
                df['adj_close'] = df['close']
                
            # Drop unneeded columns
            cols_to_keep = ['open', 'high', 'low', 'close', 'adj_close', 'volume']
            df = df[[c for c in cols_to_keep if c in df.columns]]
            
            _staleness_check(ticker, df)
            
            return df
            
        except Exception as e:
            logger.error(f"yfinance fetch failed for {ticker} (Attempt {attempt+1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                time.sleep(base_delay * (2 ** attempt)) # 2s, 4s
            else:
                logger.error(f"Failed to fetch {ticker} after {max_retries} attempts.")
                return pd.DataFrame()

def fetch_options_chain(ticker):
    """
    Fetch options chain for all available expirations.
    Uses adaptive liquidity filtering — starts strict, relaxes if too few
    ATM contracts remain (handles weekend/off-hours stale OI data).
    """
    logger.info(f"Fetching options chain for {ticker}")
    ytkr = yf.Ticker(ticker)
    
    all_chains = []
    
    try:
        expirations = ytkr.options
    except Exception as e:
        logger.error(f"Failed to fetch expirations for {ticker}: {e}")
        return pd.DataFrame()
        
    if not expirations:
        logger.warning(f"No option expirations found for {ticker}")
        return pd.DataFrame()
        
    for exp in expirations:
        try:
            chain = ytkr.option_chain(exp)
            
            calls = chain.calls.copy()
            calls['option_type'] = 'call'
            
            puts = chain.puts.copy()
            puts['option_type'] = 'put'
            
            df = pd.concat([calls, puts], ignore_index=True)
            df['expiration'] = exp
            all_chains.append(df)
            
        except Exception as e:
            logger.warning(f"Failed to fetch chain for {ticker} at {exp}: {e}")
            continue
            
    if not all_chains:
        return pd.DataFrame()
        
    full_chain = pd.concat(all_chains, ignore_index=True)
    
    rename_map = {
        'contractSymbol': 'contract_symbol',
        'lastTradeDate': 'last_trade_date',
        'lastPrice': 'last_price',
        'percentChange': 'percent_change',
        'openInterest': 'open_interest',
        'impliedVolatility': 'implied_volatility',
        'inTheMoney': 'in_the_money',
        'contractSize': 'contract_size'
    }
    full_chain = full_chain.rename(columns=rename_map)
    
    # Filter out garbage IV values (yfinance returns 0.00001 for stale/near-expiry)
    full_chain = full_chain[full_chain['implied_volatility'] > 0.001]
    
    # Adaptive tiered liquidity filter:
    # Tier 1 (strict): volume >= 10 AND open_interest >= 100
    # Tier 2 (relaxed): volume >= 10 OR open_interest >= 100
    # Tier 3 (minimal): volume >= 1 (weekend fallback — OI is often 0)
    tier1 = full_chain[(full_chain['volume'] >= 10) & (full_chain['open_interest'] >= 100)]
    
    if len(tier1) >= 20:
        filtered_chain = tier1
        filter_label = "strict (vol≥10 & OI≥100)"
    else:
        tier2 = full_chain[(full_chain['volume'] >= 10) | (full_chain['open_interest'] >= 100)]
        if len(tier2) >= 20:
            filtered_chain = tier2
            filter_label = "relaxed (vol≥10 or OI≥100)"
        else:
            tier3 = full_chain[full_chain['volume'] >= 1]
            filtered_chain = tier3
            filter_label = "minimal (vol≥1, weekend/off-hours mode)"
    
    logger.info(f"Fetched {len(full_chain)} options for {ticker}. Filtered to {len(filtered_chain)} contracts [{filter_label}].")
    return filtered_chain

def fetch_vix_term_structure():
    """
    Fetches latest VIX term structure using yfinance.
    """
    logger.info("Fetching VIX term structure from yfinance")
    vix_dict = {}
    
    for symbol in config.VIX_SYMBOLS:
        try:
            ytkr = yf.Ticker(symbol)
            # fetch last 5 days, get the most recent close
            df = ytkr.history(period="5d")
            if not df.empty:
                vix_dict[symbol] = df['Close'].iloc[-1]
            else:
                logger.warning(f"No recent data found for {symbol} via yfinance")
        except Exception as e:
            logger.error(f"Error fetching {symbol}: {e}")
            
    return vix_dict

def fetch_cross_asset_data(tickers=None, period="6mo"):
    """
    Fetch cross asset data for correlations. Returns a combined DataFrame
    or a dict of DataFrames.
    """
    if tickers is None:
        tickers = config.CROSS_ASSET_TICKERS
        
    logger.info(f"Fetching cross-asset data for {tickers}")
    
    data_dict = {}
    
    for ticker in tickers:
        df = fetch_ohlcv(ticker, period=period)
        if not df.empty:
            data_dict[ticker] = df
            
    return data_dict


# =====================================================================
# Feature 3: Earnings Calendar Overlay
# =====================================================================
def check_earnings_calendar(ticker, lookback_days=10):
    """
    Check if a ticker has upcoming earnings within the next N trading days.
    Uses yfinance's .calendar property.
    Silently returns empty result for ETFs or tickers without earnings data.
    
    Returns dict: {'has_earnings': bool, 'earnings_date': str or None, 'days_until': int or None}
    """
    try:
        ytkr = yf.Ticker(ticker)
        cal = ytkr.calendar
        
        if cal is None or (isinstance(cal, pd.DataFrame) and cal.empty):
            return {'has_earnings': False, 'earnings_date': None}
        
        # yfinance .calendar can return a DataFrame or dict depending on version
        earnings_date = None
        if isinstance(cal, dict):
            # Newer yfinance versions return a dict
            ed = cal.get('Earnings Date')
            if ed:
                if isinstance(ed, list):
                    earnings_date = pd.to_datetime(ed[0])
                else:
                    earnings_date = pd.to_datetime(ed)
        elif isinstance(cal, pd.DataFrame):
            if 'Earnings Date' in cal.index:
                ed = cal.loc['Earnings Date'].iloc[0]
                earnings_date = pd.to_datetime(ed)
        
        if earnings_date is None:
            return {'has_earnings': False, 'earnings_date': None}
        
        today = pd.Timestamp.now().normalize()
        bdays_until = np.busday_count(today.date(), earnings_date.date())
        
        if 0 <= bdays_until <= lookback_days:
            return {
                'has_earnings': True,
                'earnings_date': earnings_date.strftime('%Y-%m-%d'),
                'days_until': int(bdays_until)
            }
        
        return {'has_earnings': False, 'earnings_date': None}
        
    except Exception:
        # Silently fail for ETFs, delisted tickers, or any API errors
        return {'has_earnings': False, 'earnings_date': None}


if __name__ == "__main__":
    # Test script locally
    logging.basicConfig(level=logging.INFO)
    print("Testing yfinance_client...")
    spy_ohlcv = fetch_ohlcv("SPY", period="1mo")
    print(f"SPY OHLCV rows: {len(spy_ohlcv)}")
    
    vix_ts = fetch_vix_term_structure()
    print(f"VIX Term Structure: {vix_ts}")
    
    chain = fetch_options_chain("SPY")
    print(f"SPY Options Liquid Chain Rows: {len(chain)}")
