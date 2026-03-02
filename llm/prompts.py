import pandas as pd
import sys
import os

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

DAILY_REPORT_PROMPT = """
You are a senior volatility analyst writing a daily market volatility report. You will be given pre-computed metrics. Your job is ONLY to interpret these metrics and write a narrative. Do NOT invent any numbers — only reference the data provided below.

## Current Market Snapshot
{vix_dashboard_table}

## Realized vs Implied Volatility
{rv_iv_table}

## Expected Move vs Actual Move
{expected_move_table}

## Flagged Tickers (RV-IV divergence > {threshold} std devs)
{flagged_tickers_table}

## Regime Indicators
{regime_table}

## Regime Duration
{regime_history_table}

## Max Pain Levels
{max_pain_table}

## Greeks Snapshot
{greeks_table}

## Earnings Alerts
{earnings_table}

## Market Context
{market_context_table}

## News Sentiment
{sentiment_summary}

---

Write a report with these sections:
1. **Executive Summary** (2-3 sentences max — what is the single most important volatility signal today?)
2. **VIX & Term Structure Analysis** (1 paragraph — is the market pricing fear or complacency? Is the term structure in contango or backwardation and what does that imply?)
3. **Expected Move Analysis** (1 paragraph — are options overpricing or underpricing movement? Reference the expected vs actual move data.)
4. **Sector Spotlight** (1 paragraph — which sectors show the most interesting vol dynamics? Focus on flagged tickers. Mention any upcoming earnings.)
5. **Options Flow & Positioning** (1 paragraph — interpret max pain levels and greeks exposure. What does the gamma/delta positioning suggest?)
6. **Risk Assessment** (1 paragraph — what are the key risks? Any regime transitions underway? How long has the current regime lasted?)
7. **Actionable Takeaways** (3-4 bullet points — what should an options trader pay attention to today?)

Keep the tone professional but direct. No filler. Every sentence should convey actionable information.
Mark this as machine-generated analysis, not investment advice.
"""

def format_metrics_for_prompt(metrics_dict: dict) -> str:
    """
    Takes the structured pipeline metrics dict and formats the values into 
    aligned plain text tables to replace the vars in DAILY_REPORT_PROMPT.
    """
    
    # 1. VIX Dashboard
    vix = metrics_dict.get('vix_dashboard', {})
    vix_table = (
        f"VIX: {vix.get('vix', 'N/A')}\n"
        f"VIX9D: {vix.get('vix9d', 'N/A')}\n"
        f"VIX3M: {vix.get('vix3m', 'N/A')}\n"
        f"VIX6M: {vix.get('vix6m', 'N/A')}\n"
        f"VIX1Y: {vix.get('vix1y', 'N/A')}\n"
        f"Term Structure Shape: {vix.get('term_structure_shape', 'N/A')}\n"
        f"Current SPY Regime: {vix.get('regime', 'N/A')}"
    )
    
    # 2. RV/IV Table
    tickers = metrics_dict.get('tickers', {})
    rv_iv_lines = ["| Ticker | IV Rank | IV %ile | RV(20d) | RV-IV Spread | Flagged |"]
    rv_iv_lines.append("|--------|---------|---------|---------|--------------|---------|")
    
    flagged_table = []
    regime_table = []
    expected_move_lines = ["| Ticker | Expected Move | Actual Move | DTE | Pricing |"]
    expected_move_lines.append("|--------|--------------|-------------|-----|---------|")
    
    for tkr, data in tickers.items():
        iv_r = data.get('iv_rank')
        iv_p = data.get('iv_percentile')
        rv_dict = data.get('realized_vol', {})
        rv_20 = rv_dict.get(20, {}).get('cc')
        spread = data.get('rv_iv_spread')
        flagged = data.get('flagged', False)
        
        iv_r_str = f"{iv_r:.1f}" if iv_r is not None else "N/A"
        iv_p_str = f"{iv_p:.1f}" if iv_p is not None else "N/A"
        rv_20_str = f"{rv_20*100:.1f}%" if rv_20 is not None else "N/A"
        spread_str = f"{spread:.1f}%" if spread is not None else "N/A"
        flag_str = "YES" if flagged else "No"
        
        rv_iv_lines.append(f"| {tkr:<6} | {iv_r_str:<7} | {iv_p_str:<7} | {rv_20_str:<7} | {spread_str:<12} | {flag_str:<7} |")
        
        if flagged or tkr == "SPY":
            garch = data.get('garch_forecast')
            hurst = data.get('hurst')
            garch_str = f"{garch:.2f}%" if garch is not None else "N/A"
            hurst_str = f"{hurst:.2f}" if hurst is not None else "N/A"
            
            if flagged:
                flagged_table.append(f"- {tkr}: Spread = {spread_str}, GARCH(5d) forecast: {garch_str}, Hurst: {hurst_str}")
                
            if tkr == "SPY":
                regime_table.append(f"- SPY GARCH(1,1) 5d forecast: {garch_str}")
                regime_table.append(f"- SPY Hurst Exponent: {hurst_str}")
        
        # Feature 1: Expected Move
        em = data.get('expected_move')
        if em:
            em_exp = f"±{em['expected_move_pct']:.2f}%"
            em_act = f"{em['actual_move_pct']:.2f}%" if em.get('actual_move_pct') is not None else "N/A"
            em_pricing = "Overpriced" if em.get('overpriced') else "Underpriced" if em.get('overpriced') is False else "N/A"
            expected_move_lines.append(f"| {tkr:<6} | {em_exp:<12} | {em_act:<11} | {em.get('dte', 'N/A'):<3} | {em_pricing:<7} |")

    rv_iv_table = "\n".join(rv_iv_lines)
    flag_table_str = "\n".join(flagged_table) if flagged_table else "None"
    regime_table_str = "\n".join(regime_table) if regime_table else "None"
    expected_move_table = "\n".join(expected_move_lines)
    
    # Regime History (Feature 6)
    rh = metrics_dict.get("regime_history", {})
    regime_history_table = (
        f"Current Regime: {rh.get('current_regime', 'unknown')}\n"
        f"Consecutive Days: {rh.get('consecutive_days', 0)}"
    )
    transitions = rh.get('last_transitions', [])
    if transitions:
        regime_history_table += "\nRecent Transitions:\n"
        for t in transitions:
            regime_history_table += f"  {t['date']}: {t['from']} → {t['to']}\n"
    
    # Max Pain (Feature 4)
    mp_lines = []
    for tkr, mp in metrics_dict.get("max_pain", {}).items():
        mp_lines.append(f"- {tkr}: Max Pain Strike = ${mp['max_pain_strike']:.0f} (Exp: {mp.get('expiration', 'N/A')})")
    max_pain_table = "\n".join(mp_lines) if mp_lines else "None"
    
    # Greeks (Feature 7)
    greeks_lines = ["| Ticker | Net Delta | Net Gamma | Call Δ | Put Δ |"]
    greeks_lines.append("|--------|-----------|-----------|-------|-------|")
    for tkr, g in metrics_dict.get("greeks_snapshot", {}).items():
        greeks_lines.append(f"| {tkr:<6} | {g['net_delta']:>9,.0f} | {g['net_gamma']:>9,.0f} | {g['call_delta']:>5,.0f} | {g['put_delta']:>5,.0f} |")
    greeks_table = "\n".join(greeks_lines) if len(greeks_lines) > 2 else "None"
    
    # Earnings (Feature 3)
    earnings_flags = metrics_dict.get("earnings_flags", {})
    if earnings_flags:
        earnings_lines = []
        for tkr, info in earnings_flags.items():
            earnings_lines.append(f"- {tkr}: Earnings on {info['earnings_date']} ({info.get('days_until', '?')} trading days away)")
        earnings_table = "\n".join(earnings_lines)
    else:
        earnings_table = "No tracked tickers reporting earnings within 5 trading days."
    
    # Market Context
    mc_lines = []
    breadth = metrics_dict.get("market_breadth", {})
    adv = breadth.get("advancing", 0)
    dec = breadth.get("declining", 0)
    rt = breadth.get("ratio", 1.0)
    mc_lines.append(f"Sector Breadth (Advancing/Declining): {adv}/{dec} (Ratio {rt:.2f})")
    
    corrs = metrics_dict.get("cross_asset_correlations", {})
    if corrs and "SPY" in corrs:
        spy_corrs = corrs["SPY"]
        c_str = ", ".join([f"{k}: {v:.2f}" for k,v in spy_corrs.items() if k != "SPY"])
        mc_lines.append(f"SPY Correlations (60d log returns): {c_str}")
        
    mc_str = "\n".join(mc_lines) if mc_lines else "None"
    
    # Sentiment
    sent = metrics_dict.get("news_sentiment", {})
    sent_str = (
        f"Classification: {sent.get('classification', 'N/A')}\n"
        f"Mean Score: {sent.get('score', 'N/A')}\n"
        f"Top Headlines: {', '.join(sent.get('top_headlines', []))}"
    )

    # Format the prompt
    filled_prompt = DAILY_REPORT_PROMPT.format(
        vix_dashboard_table=vix_table,
        rv_iv_table=rv_iv_table,
        expected_move_table=expected_move_table,
        threshold=config.GARCH_DIVERGENCE_THRESHOLD,
        flagged_tickers_table=flag_table_str,
        regime_table=regime_table_str,
        regime_history_table=regime_history_table,
        max_pain_table=max_pain_table,
        greeks_table=greeks_table,
        earnings_table=earnings_table,
        market_context_table=mc_str,
        sentiment_summary=sent_str
    )
    
    return filled_prompt
