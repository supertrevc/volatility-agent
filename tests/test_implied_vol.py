import pytest
import pandas as pd
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from compute import implied_vol

def test_iv_rank():
    """If current IV = 30, min = 10, max = 50 -> rank should be 50.0."""
    history = pd.Series([10.0, 20.0, 50.0, 40.0, 15.0])
    current_iv = 30.0
    
    rank = implied_vol.iv_rank(current_iv, history)
    
    assert rank == 50.0
    
def test_iv_rank_flat():
    """If max == min, rank should default to 50."""
    history = pd.Series([20.0, 20.0, 20.0])
    rank = implied_vol.iv_rank(20.0, history)
    assert rank == 50.0
    
def test_iv_rank_bounds():
    """Should be clamped between 0 and 100."""
    history = pd.Series([10.0, 20.0, 50.0])
    
    assert implied_vol.iv_rank(5.0, history) == 0.0
    assert implied_vol.iv_rank(60.0, history) == 100.0

def test_iv_percentile():
    """Test IV percentile with a known distribution."""
    # 10 days of history
    # 5 days below 30, 4 days above, 1 day exactly 30
    history = pd.Series([10, 15, 20, 25, 29, 30, 35, 40, 45, 50])
    current_iv = 30.0
    
    pctile = implied_vol.iv_percentile(current_iv, history)
    # 5 days < 30 out of 10 days = 50%
    assert pctile == 50.0
