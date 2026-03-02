import pytest
import pandas as pd
import numpy as np
from unittest.mock import patch, MagicMock
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from compute import pipeline

@patch('data.yfinance_client.fetch_ohlcv')
@patch('data.yfinance_client.fetch_options_chain')
@patch('data.yfinance_client.fetch_vix_term_structure')
@patch('data.cboe_client.fetch_vix_term_structure_cboe')
@patch('data.fred_client.fetch_all_macro')
@patch('data.news_sentiment.fetch_rss_sentiment')
@patch('data.news_sentiment.aggregate_daily_sentiment')
@patch('data.db.insert_vix_data')
@patch('data.db.insert_macro_data')
@patch('data.db.insert_ohlcv')
@patch('data.db.insert_options_chain')
@patch('data.db.insert_computed_metrics')
@patch('data.db.get_iv_history')
def test_run_pipeline_mocked(mock_get_iv, mock_ins_metrics, mock_ins_opt, mock_ins_ohlcv, 
                            mock_ins_macro, mock_ins_vix, mock_agg_sent, mock_rss, 
                            mock_fred, mock_cboe, mock_yf_vix, mock_yf_chain, mock_yf_ohlcv):
                            
    """Use mocked data to verify the pipeline returns expected dict structure."""
    
    # Setup Mocks
    mock_yf_vix.return_value = {'^VIX': 20.0, '^VIX9D': 18.0, '^VIX3M': 22.0, '^VIX6M': 23.0, '^VIX1Y': 24.0}
    mock_fred.return_value = {'DGS10': 4.5}
    
    # 100 days of price data for SPY
    dates = pd.date_range(end='2024-01-01', periods=100)
    prices = np.linspace(100, 110, 100)
    mock_df = pd.DataFrame({
        'open': prices, 'high': prices + 1, 'low': prices - 1, 'close': prices, 'adj_close': prices, 'volume': 1000
    }, index=dates)
    mock_yf_ohlcv.return_value = mock_df
    
    # Mock options chain
    chain_df = pd.DataFrame({
        'strike': [100, 105, 110],
        'implied_volatility': [0.15, 0.20, 0.25], # ATM roughly 20%
        'option_type': ['call', 'call', 'put'],
        'volume': [1000, 500, 1500]
    })
    mock_yf_chain.return_value = chain_df
    
    # Mock IV history
    mock_get_iv.return_value = pd.Series([15.0, 18.0, 25.0]) # historical IV pct
    
    # Mock Sentiment
    mock_agg_sent.return_value = {"score": 0.5, "classification": "bullish", "top_headlines": []}
    
    # Run pipeline
    metrics = pipeline.run_pipeline("test_run_id", "daily")
    
    # Assertions
    assert metrics["run_id"] == "test_run_id"
    assert "date" in metrics
    assert metrics["vix_dashboard"]["vix"] == 20.0
    assert metrics["vix_dashboard"]["term_structure_shape"] == "contango"
    
    assert "SPY" in metrics["tickers"]
    spy_metrics = metrics["tickers"]["SPY"]
    assert "realized_vol" in spy_metrics
    assert spy_metrics["iv_percentile"] is not None
    assert spy_metrics["put_call_ratio"] == 1.0 # 1500 put / 1500 call
    
    # Test Flagging (Divergence exceed check)
    # rv will be extremely low (roughly 0) because prices are a flat line (linspace)
    # IV = 0.20 (20%)
    # Spread approx 20%. Threshold check is `spread_abs > (current_rv_pct * 0.3)`
    # Since rv is ~0, current_rv_pct * 0.3 is ~0. Spread > 0 is True, so SPY should be flagged.
    assert spy_metrics["flagged"] == True
    assert "SPY" in metrics["flagged_tickers"]
