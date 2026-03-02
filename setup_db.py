import sqlite3
import os
import config

def setup_database():
    """Initializes the SQLite database schema if it doesn't already exist."""
    
    # Ensure the directory exists
    db_dir = os.path.dirname(config.DB_PATH)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir)
        
    conn = sqlite3.connect(config.DB_PATH)
    cursor = conn.cursor()

    # Create OHLCV table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ohlcv (
            ticker TEXT,
            date TEXT,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            adj_close REAL,
            volume INTEGER,
            PRIMARY KEY (ticker, date)
        )
    """)

    # Create Options Chain table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS options_chain (
            ticker TEXT,
            date TEXT,
            expiration TEXT,
            strike REAL,
            option_type TEXT,
            bid REAL,
            ask REAL,
            last_price REAL,
            volume INTEGER,
            open_interest INTEGER,
            implied_volatility REAL,
            PRIMARY KEY (ticker, date, expiration, strike, option_type)
        )
    """)

    # Create VIX Data table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vix_data (
            date TEXT PRIMARY KEY,
            vix REAL,
            vix9d REAL,
            vix3m REAL,
            vix6m REAL,
            vix1y REAL
        )
    """)

    # Create Macro Data table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS macro_data (
            date TEXT,
            metric_name TEXT,
            value REAL,
            PRIMARY KEY (date, metric_name)
        )
    """)

    # Create Computed Metrics table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS computed_metrics (
            run_id TEXT,
            ticker TEXT,
            date TEXT,
            metric_name TEXT,
            value REAL,
            PRIMARY KEY (run_id, ticker, date, metric_name)
        )
    """)

    # Create Run History table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS run_history (
            run_id TEXT PRIMARY KEY,
            run_date TEXT,
            run_type TEXT,
            status TEXT,
            report_path TEXT
        )
    """)

    # Create News Sentiment table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS news_sentiment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            source TEXT,
            headline TEXT,
            sentiment_score REAL,
            ticker_mentions TEXT
        )
    """)

    # Create Indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ohlcv_date ON ohlcv (date);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_options_chain_date ON options_chain (date);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_macro_data_date ON macro_data (date);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_computed_metrics_run_id ON computed_metrics (run_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_computed_metrics_date ON computed_metrics (date);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_sentiment_date ON news_sentiment (date);")

    conn.commit()
    conn.close()
    
    print(f"Database initialized at {config.DB_PATH}")

if __name__ == "__main__":
    setup_database()
