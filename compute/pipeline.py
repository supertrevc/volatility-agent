import logging
import time
from datetime import datetime
import pandas as pd
import numpy as np

import config
from data import yfinance_client, cboe_client, fred_client, news_sentiment, db
from compute import realized_vol, implied_vol, vol_regime, vol_surface, vol_cone, market_context, options_flow

logger = logging.getLogger(__name__)

def run_pipeline(run_id: str, run_type: str = "daily") -> dict:
    """
    Execute the full computation pipeline. Returns a structured metrics dict
    that will be passed to the LLM synthesizer.
    """
    start_time = time.time()
    logger.info(f"Starting pipeline run {run_id} ({run_type})")
    
    today_str = datetime.now().strftime('%Y-%m-%d')
    metrics_report = {
        "run_id": run_id,
        "date": today_str,
        "vix_dashboard": {},
        "tickers": {},
        "vol_cone": {},
        "cross_asset_correlations": {},
        "market_breadth": {},
        "news_sentiment": {},
        "flagged_tickers": [],
        # NEW feature keys
        "max_pain": {},          # Feature 4
        "vrp_timeseries": {},    # Feature 5
        "regime_history": {},    # Feature 6
        "greeks_snapshot": {},   # Feature 7
        "earnings_flags": {},    # Feature 3
    }
    
    # ---------------------------------------------------------
    # STEP 1: DATA PULL
    # ---------------------------------------------------------
    step1_start = time.time()
    logger.info("Step 1: Data Pull")
    
    # VIX
    vix_data = yfinance_client.fetch_vix_term_structure()
    if not vix_data:
        vix_data = cboe_client.fetch_vix_term_structure_cboe()
    if vix_data:
        db.insert_vix_data(today_str, vix_data)
        
    # Macro
    macro_data = fred_client.fetch_all_macro()
    if macro_data:
        db.insert_macro_data(today_str, macro_data)
        
    # Tickers
    all_price_data = {}
    options_data = {}
    
    all_tickers = list(set(config.TRACKED_TICKERS + config.CROSS_ASSET_TICKERS))
    for ticker in all_tickers:
        df = yfinance_client.fetch_ohlcv(ticker, period="1y")
        if not df.empty:
            db.insert_ohlcv(ticker, df)
            all_price_data[ticker] = df
            
        # Options chain only for primary tracked tickers to save time/requests
        if ticker in config.TRACKED_TICKERS:
            chain_df = yfinance_client.fetch_options_chain(ticker)
            if not chain_df.empty:
                db.insert_options_chain(ticker, today_str, chain_df)
                options_data[ticker] = chain_df

    # Sentiment
    headlines = news_sentiment.fetch_rss_sentiment()
    sentiment_agg = news_sentiment.aggregate_daily_sentiment(headlines)
    metrics_report["news_sentiment"] = sentiment_agg
    
    # Feature 3: Earnings Calendar — use EARNINGS_WATCH_TICKERS (individual stocks)
    logger.info("Checking earnings calendar for %d unique tickers...", len(set(config.EARNINGS_WATCH_TICKERS)))
    earnings_tickers = list(dict.fromkeys(config.EARNINGS_WATCH_TICKERS))  # deduplicate, preserve order
    for ticker in earnings_tickers:
        earnings_info = yfinance_client.check_earnings_calendar(ticker, lookback_days=10)
        if earnings_info.get('has_earnings'):
            metrics_report["earnings_flags"][ticker] = earnings_info
    logger.info("Found %d tickers with upcoming earnings", len(metrics_report["earnings_flags"]))
    
    logger.info(f"Data Pull completed in {time.time() - step1_start:.2f}s")

    # ---------------------------------------------------------
    # STEP 2 & 3: COMPUTE METRICS & DEEP DIVE
    # ---------------------------------------------------------
    step2_start = time.time()
    logger.info("Step 2 & 3: Compute Metrics and Deep Dive")
    
    # Base VIX setup
    vix_val = vix_data.get('^VIX', 15.0) if vix_data else 15.0
    vix_3m = vix_data.get('^VIX3M', vix_val) if vix_data else vix_val
    
    # Term Structure Shape
    ts_shape = "mixed"
    if vix_data and len(vix_data) >= 3:
        try:
            if vix_data['^VIX9D'] < vix_data['^VIX'] < vix_data['^VIX3M']:
                ts_shape = "contango"
            elif vix_data['^VIX9D'] > vix_data['^VIX'] > vix_data['^VIX3M']:
                ts_shape = "backwardation"
        except KeyError:
            pass

    metrics_report["vix_dashboard"] = {
        "vix": vix_val,
        "vix9d": vix_data.get('^VIX9D') if vix_data else None,
        "vix3m": vix_3m,
        "vix6m": vix_data.get('^VIX6M') if vix_data else None,
        "vix1y": vix_data.get('^VIX1Y') if vix_data else None,
        "term_structure_shape": ts_shape,
        "regime": "low_vol" # Placeholder, will update later if SPY used
    }
    
    spy_df = all_price_data.get('SPY')
    if spy_df is not None and not spy_df.empty:
        vol_cone_df = vol_cone.build_vol_cone(spy_df, config.VOL_WINDOWS)
        metrics_report["vol_cone"] = vol_cone_df.reset_index().to_dict(orient="records")
    
    for ticker in config.TRACKED_TICKERS:
        df = all_price_data.get(ticker)
        chain_df = options_data.get(ticker)
        
        if df is None or df.empty:
            continue
            
        ticker_metrics = {}
        
        # Realized Vol
        rv_dict = realized_vol.compute_all_rv(df, config.VOL_WINDOWS)
        ticker_metrics["realized_vol"] = rv_dict
        
        # Current IV (approx from options chain if available, else None)
        current_iv = None
        current_price = df['close'].iloc[-1]
        if chain_df is not None and not chain_df.empty:
            # Adaptive ATM range: try ±5%, then ±10%, then ±15%
            for pct in [0.05, 0.10, 0.15]:
                atm = chain_df[
                    (chain_df['strike'] > current_price * (1 - pct)) &
                    (chain_df['strike'] < current_price * (1 + pct)) &
                    (chain_df['implied_volatility'] > 0.01) &  # skip garbage IV
                    (chain_df['implied_volatility'] < 5.0)     # skip unreasonable IV
                ]
                if not atm.empty:
                    current_iv = atm['implied_volatility'].mean() * 100.0
                    break # Convert to percentage
                
        # Save IV for history
        if current_iv is not None:
            db.insert_computed_metrics(run_id, ticker, today_str, {"implied_volatility": current_iv})
            
        # IV metrics
        iv_hist = db.get_iv_history(ticker, config.IV_LOOKBACK_DAYS)
        rv_20d = rv_dict.get(20, {}).get("cc")
        if current_iv and rv_20d:
            current_rv_pct = rv_20d * 100.0
        else:
            current_rv_pct = None
            
        iv_metrics = implied_vol.compute_iv_metrics(ticker, current_iv, iv_hist, current_rv_pct)
        ticker_metrics.update(iv_metrics)
        
        # Skew & PCR
        skew_metric = None
        pcr = None
        if chain_df is not None and not chain_df.empty:
            pcr = market_context.compute_put_call_ratio(chain_df)
            skew_metric = vol_surface.compute_skew_metric(chain_df, current_price)
            if skew_metric is not None:
                skew_metric *= 100.0 # to pct
                
        ticker_metrics["skew_metric"] = skew_metric
        ticker_metrics["put_call_ratio"] = pcr
        
        # Feature 1: Expected Move vs Actual Move
        expected_move = implied_vol.compute_expected_move(chain_df, df, current_price)
        ticker_metrics["expected_move"] = expected_move
        
        # Feature 2: Per-Ticker IV Term Structure
        iv_ts = implied_vol.compute_iv_term_structure(chain_df)
        ticker_metrics["iv_term_structure"] = iv_ts
        
        # Earnings flag reference
        ticker_metrics["earnings"] = metrics_report["earnings_flags"].get(ticker)
        
        # Flagging & Deep Dive
        flagged = False
        if current_iv and current_rv_pct:
            spread_abs = abs(current_iv - current_rv_pct)
            if spread_abs > (current_rv_pct * 0.3): # proxy: spread is > 30% of RV
                flagged = True
                
        if flagged:
            metrics_report["flagged_tickers"].append(ticker)
            
        ticker_metrics["flagged"] = flagged
        ticker_metrics["garch_forecast"] = None
        ticker_metrics["hurst"] = None
        
        if flagged or ticker == "SPY":
            returns = np.log(df['close'] / df['close'].shift(1)).dropna()
            
            day1_var, day5_var = vol_regime.fit_garch(returns)
            ticker_metrics["garch_forecast"] = day5_var * 100.0 if day5_var else None
            
            hurst = vol_regime.compute_hurst(df['close'])
            ticker_metrics["hurst"] = hurst
            
            ewma_vol = vol_regime.compute_ewma(returns)
            
            regime = vol_regime.classify_regime(vix_val, hurst, day5_var, ewma_vol)
            if ticker == "SPY":
                metrics_report["vix_dashboard"]["regime"] = regime
                # Save regime to DB for Feature 6 history tracking
                db.insert_computed_metrics(run_id, 'SPY', today_str, {"regime": regime})
                
        metrics_report["tickers"][ticker] = ticker_metrics
        
        # Save key metrics to DB
        db.insert_computed_metrics(run_id, ticker, today_str, {
            "rv_20d_cc": rv_dict.get(20, {}).get("cc"),
            "iv_rank": iv_metrics.get("iv_rank"),
            "put_call_ratio": pcr
        })
        
    logger.info(f"Compute Metrics completed in {time.time() - step2_start:.2f}s")
    
    # ---------------------------------------------------------
    # STEP 4: MARKET CONTEXT & NEW FEATURES
    # ---------------------------------------------------------
    step3_start = time.time()
    logger.info("Step 4: Market Context & New Features")
    
    # Cross asset correlation
    cross_asset_dict = {t: all_price_data[t] for t in config.CROSS_ASSET_TICKERS if t in all_price_data}
    metrics_report["cross_asset_correlations"] = market_context.compute_cross_asset_correlations(cross_asset_dict)
    
    # Breadth (sector ETFs)
    sector_etfs = ["XLF", "XLE", "XLK", "XLV", "XLI", "XLP", "XLU", "XLRE", "XLC", "XLB", "XLY"]
    sector_dict = {t: all_price_data[t] for t in sector_etfs if t in all_price_data}
    metrics_report["market_breadth"] = market_context.compute_advance_decline(sector_dict)
    
    # Feature 4: Max Pain for SPY and QQQ
    for mp_ticker in ['SPY', 'QQQ']:
        if mp_ticker in options_data:
            mp = options_flow.compute_max_pain(options_data[mp_ticker])
            if mp:
                metrics_report["max_pain"][mp_ticker] = mp
                
    # Feature 5: VRP Time Series for SPY
    metrics_report["vrp_timeseries"]["SPY"] = implied_vol.compute_vrp_timeseries("SPY", db)
    
    # Feature 6: Regime Duration & Transition History
    metrics_report["regime_history"] = vol_regime.get_regime_history(db)
    
    # Feature 7: Greeks Snapshot for SPY and QQQ
    for g_ticker in ['SPY', 'QQQ']:
        if g_ticker in options_data and g_ticker in all_price_data:
            cp = all_price_data[g_ticker]['close'].iloc[-1]
            greeks = vol_surface.compute_aggregate_greeks(options_data[g_ticker], cp)
            if greeks:
                metrics_report["greeks_snapshot"][g_ticker] = greeks
    
    logger.info(f"Market Context completed in {time.time() - step3_start:.2f}s")
    logger.info(f"Full pipeline completed in {time.time() - start_time:.2f}s")
    
    return metrics_report
