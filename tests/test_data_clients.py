import pytest
import logging
from unittest.mock import patch, MagicMock
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data import yfinance_client

def test_fetch_ohlcv_columns():
    """Smoke test: verify dataframe has expected cols."""
    # We shouldn't hit the real API in unit tests ideally, but smoke test implies a live check.
    # We will do a real API call but mock _staleness_check or keep it minimal
    df = yfinance_client.fetch_ohlcv("SPY", period="5d")
    
    assert not df.empty
    for col in ['open', 'high', 'low', 'close', 'adj_close', 'volume']:
        assert col in df.columns

def test_staleness_check_warning(caplog):
    """Test that staleness check triggers a warning for stale data."""
    import pandas as pd
    
    # Create fake dataframe ending 10 days ago
    dates = pd.date_range(end=pd.Timestamp.now() - pd.Timedelta(days=10), periods=5)
    df = pd.DataFrame({'close': [1,2,3,4,5]}, index=dates)
    
    with caplog.at_level(logging.WARNING):
        yfinance_client._staleness_check("FAKE", df)
        
    assert "STALE DATA WARNING" in caplog.text
    assert "FAKE" in caplog.text
