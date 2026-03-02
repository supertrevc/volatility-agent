import pytest
import pandas as pd
import numpy as np

import sys
import os

# Add parent dir to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from compute import realized_vol

def test_close_to_close_vol():
    """Test close-to-close vol against a manually computed known value."""
    # Create simple price series: 100, 101, 102, 101, 100
    prices = pd.Series([100.0, 101.0, 102.0, 101.0, 100.0])
    
    # Manual log returns
    # r1 = ln(101/100) = 0.00995033
    # r2 = ln(102/101) = 0.00985233
    # r3 = ln(101/102) = -0.00985233
    # r4 = ln(100/101) = -0.00995033
    # mean return = 0
    # True daily variance = sum(r^2)/3 = (+0.00995^2 + 0.00985^2 + (-0.00985)^2 + (-0.00995)^2)/3
    # = (0.00009901 + 0.00009707 + 0.00009707 + 0.00009901) / 3 = 0.00039216 / 3 = 0.00013072
    # std = sqrt(0.00013072) = 0.011433
    # Ann = 0.011433 * sqrt(252) = 0.18149
    
    vol = realized_vol.close_to_close_vol(prices, window=4)
    # the 4th index (length 5, window 4) should have the result
    assert not np.isnan(vol.iloc[-1])
    assert abs(vol.iloc[-1] - 0.181) < 0.005
    
def test_yang_zhang_gap_behavior():
    """Verify that Yang-Zhang vol captures overnight gaps unlike close-to-close."""
    
    # Series with flat intraday but huge overnight gaps
    # Day 1: O=100, C=100
    # Day 2: O=110, C=110 (gap up)
    # Day 3: O=90,  C=90  (gap down)
    
    df = pd.DataFrame({
        'open': [100, 110, 90],
        'high': [100.1, 110.1, 90.1],
        'low': [99.9, 109.9, 89.9],
        'close': [100, 110, 90]
    })
    
    cc = realized_vol.close_to_close_vol(df['close'], window=2).iloc[-1]
    yz = realized_vol.yang_zhang_vol(df['open'], df['high'], df['low'], df['close'], window=2).iloc[-1]
    
    # Both should register the gap because close-to-close sees C yesterday vs C today (110 vs 90)
    assert not np.isnan(cc)
    assert not np.isnan(yz)
    
    # Now consider flat close-to-close but volatile overnight + reversing intraday
    # Day 1: C=100
    # Day 2: O=110, C=100
    # Day 3: O=90, C=100
    df2 = pd.DataFrame({
        'open': [100, 110, 90],
        'high': [100, 110, 100],
        'low': [100, 100, 90],
        'close': [100, 100, 100]
    })
    
    cc2 = realized_vol.close_to_close_vol(df2['close'], window=2).iloc[-1]
    yz2 = realized_vol.yang_zhang_vol(df2['open'], df2['high'], df2['low'], df2['close'], window=2).iloc[-1]
    
    # close to close is essentially 0 because closes are constantly 100
    # but yang zhang should be large due to open/high/low movements
    assert cc2 == 0.0
    assert yz2 > 0.1
