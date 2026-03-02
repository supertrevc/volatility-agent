import sqlite3
import pandas as pd
import sys
import os

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

def get_connection():
    """Returns a sqlite3 connection with Row factory."""
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def insert_ohlcv(ticker, df):
    """Bulk insert OHLCV data from a pandas DataFrame."""
    if df.empty:
        return
        
    conn = get_connection()
    # Reset index if date is index
    if df.index.name == 'Date' or isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index()
        # Rename standard yfinance columns to lowercase match our schema
        df = df.rename(columns={
            'Date': 'date', 'Open': 'open', 'High': 'high', 
            'Low': 'low', 'Close': 'close', 'Adj Close': 'adj_close', 
            'Volume': 'volume'
        })
        
    # Ensure date is string
    if pd.api.types.is_datetime64_any_dtype(df['date']):
        df['date'] = df['date'].dt.strftime('%Y-%m-%d')
        
    df['ticker'] = ticker
    
    # Select only the columns we need
    cols = ['ticker', 'date', 'open', 'high', 'low', 'close', 'adj_close', 'volume']
    
    # Add missing columns with None/NaN if any
    for col in cols:
        if col not in df.columns:
            df[col] = None
            
    df_to_insert = df[cols]
    
    # Use executemany for bulk insert
    query = f"""
        INSERT OR REPLACE INTO ohlcv ({','.join(cols)})
        VALUES ({','.join(['?'] * len(cols))})
    """
    
    try:
        with conn:
            conn.executemany(query, df_to_insert.values.tolist())
    except Exception as e:
        print(f"Error inserting OHLCV for {ticker}: {e}")
    finally:
        conn.close()

def insert_options_chain(ticker, date, chain_df):
    """Insert options chain data for a specific ticker and date."""
    if chain_df.empty:
        return
        
    conn = get_connection()
    chain_df = chain_df.copy()
    chain_df['ticker'] = ticker
    chain_df['date'] = date
    
    # Ensure columns match our schema
    cols = ['ticker', 'date', 'expiration', 'strike', 'option_type', 
            'bid', 'ask', 'last_price', 'volume', 'open_interest', 'implied_volatility']
            
    # Map yfinance columns to our schema
    col_mapping = {
        'strike': 'strike',
        'bid': 'bid',
        'ask': 'ask',
        'lastPrice': 'last_price',
        'volume': 'volume',
        'openInterest': 'open_interest',
        'impliedVolatility': 'implied_volatility'
    }
    
    for old, new in col_mapping.items():
        if old in chain_df.columns:
            chain_df = chain_df.rename(columns={old: new})
            
    # Add missing cols if any
    for col in cols:
        if col not in chain_df.columns:
            chain_df[col] = None
            
    df_to_insert = chain_df[cols]
    
    query = f"""
        INSERT OR REPLACE INTO options_chain ({','.join(cols)})
        VALUES ({','.join(['?'] * len(cols))})
    """
    
    try:
        with conn:
            conn.executemany(query, df_to_insert.values.tolist())
    except Exception as e:
        print(f"Error inserting options chain for {ticker}: {e}")
    finally:
        conn.close()

def insert_vix_data(date, vix_dict):
    """Insert VIX term structure data."""
    conn = get_connection()
    
    query = """
        INSERT OR REPLACE INTO vix_data (date, vix, vix9d, vix3m, vix6m, vix1y)
        VALUES (?, ?, ?, ?, ?, ?)
    """
    
    values = (
        date,
        vix_dict.get('^VIX'),
        vix_dict.get('^VIX9D'),
        vix_dict.get('^VIX3M'),
        vix_dict.get('^VIX6M'),
        vix_dict.get('^VIX1Y')
    )
    
    try:
        with conn:
            conn.execute(query, values)
    except Exception as e:
        print(f"Error inserting VIX data: {e}")
    finally:
        conn.close()

def insert_macro_data(date, metrics_dict):
    """Insert macroeconomic data."""
    conn = get_connection()
    
    query = """
        INSERT OR REPLACE INTO macro_data (date, metric_name, value)
        VALUES (?, ?, ?)
    """
    
    values = [(date, name, val) for name, val in metrics_dict.items()]
    
    try:
        with conn:
            conn.executemany(query, values)
    except Exception as e:
        print(f"Error inserting macro data: {e}")
    finally:
        conn.close()

def insert_computed_metrics(run_id, ticker, date, metrics_dict):
    """Insert computed volatility metrics."""
    conn = get_connection()
    
    query = """
        INSERT OR REPLACE INTO computed_metrics (run_id, ticker, date, metric_name, value)
        VALUES (?, ?, ?, ?, ?)
    """
    
    values = [(run_id, ticker, date, name, val) for name, val in metrics_dict.items() if val is not None]
    
    try:
        with conn:
            conn.executemany(query, values)
    except Exception as e:
        print(f"Error inserting computed metrics for {ticker}: {e}")
    finally:
        conn.close()

def get_ohlcv(ticker, start_date=None, end_date=None):
    """Retrieve OHLCV data as a pandas DataFrame."""
    conn = get_connection()
    
    query = "SELECT * FROM ohlcv WHERE ticker = ?"
    params = [ticker]
    
    if start_date:
        query += " AND date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND date <= ?"
        params.append(end_date)
        
    query += " ORDER BY date ASC"
    
    try:
        df = pd.read_sql_query(query, conn, params=params)
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
            df = df.set_index('date')
        return df
    finally:
        conn.close()

def get_latest_vix():
    """Retrieve the most recent VIX data row."""
    conn = get_connection()
    
    query = "SELECT * FROM vix_data ORDER BY date DESC LIMIT 1"
    
    try:
        cursor = conn.cursor()
        cursor.execute(query)
        row = cursor.fetchone()
        
        if row:
            return dict(row)
        return None
    finally:
        conn.close()

def get_iv_history(ticker, lookback_days=252):
    """Retrieve implied volatility history for a ticker."""
    conn = get_connection()
    
    # We query from computed_metrics where metric_name is 'implied_volatility'
    # Wait, the spec says "for IV rank/percentile calculation"
    # It might be stored in computed_metrics or we can get it from options_chain 
    # (e.g., 30-day ATM IV). But usually IV is saved per ticker per day.
    # Let's assume the pipeline saves 'implied_volatility' daily into computed_metrics.
    query = """
        SELECT date, value as implied_volatility 
        FROM computed_metrics 
        WHERE ticker = ? AND metric_name = 'implied_volatility'
        ORDER BY date DESC LIMIT ?
    """
    
    try:
        df = pd.read_sql_query(query, conn, params=[ticker, lookback_days])
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
            df = df.sort_values('date') # return in chronological order
            df = df.set_index('date')
            return df['implied_volatility']
        return pd.Series(dtype=float)
    finally:
        conn.close()

def save_run(run_id, run_type, status, report_path):
    """Save a run summary to the history table."""
    from datetime import datetime
    import pytz
    
    tz = pytz.timezone(config.REPORT_TIMEZONE)
    run_date = datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')
    
    conn = get_connection()
    
    query = """
        INSERT INTO run_history (run_id, run_date, run_type, status, report_path)
        VALUES (?, ?, ?, ?, ?)
    """
    
    try:
        with conn:
            conn.execute(query, (run_id, run_date, run_type, status, report_path))
    except Exception as e:
        print(f"Error saving run history: {e}")
    finally:
        conn.close()
