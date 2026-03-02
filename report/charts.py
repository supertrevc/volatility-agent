import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import json

import sys
import os

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

def _to_html(fig):
    """Convert Plotly figure to HTML div"""
    return fig.to_html(full_html=False, include_plotlyjs='cdn')

def vix_term_structure_chart(vix_dashboard_dict):
    """
    Line chart showing VIX, VIX9D, VIX3M, VIX6M, VIX1Y.
    """
    symbols = ['VIX9D', 'VIX', 'VIX3M', 'VIX6M', 'VIX1Y']
    vals = [
        vix_dashboard_dict.get('vix9d'),
        vix_dashboard_dict.get('vix'),
        vix_dashboard_dict.get('vix3m'),
        vix_dashboard_dict.get('vix6m'),
        vix_dashboard_dict.get('vix1y')
    ]
    
    # filter Nones
    data = [(s, v) for s,v in zip(symbols, vals) if v is not None]
    if not data:
        return ""
        
    x = [d[0] for d in data]
    y = [d[1] for d in data]
    
    fig = go.Figure(data=go.Scatter(x=x, y=y, mode='lines+markers', line=dict(color='white', width=3)))
    
    # Color based on shape
    shape = vix_dashboard_dict.get('term_structure_shape', 'mixed')
    line_color = '#00E676' if shape == 'contango' else '#F44336' if shape == 'backwardation' else '#FFC107'
    
    fig.update_traces(line_color=line_color, marker=dict(size=10, color=line_color))
    
    fig.update_layout(
        title="VIX Term Structure",
        xaxis_title="Tenor",
        yaxis_title="Volatility Level",
        template='plotly_dark',
        height=400,
        margin=dict(l=20, r=20, t=50, b=20)
    )
    
    return _to_html(fig)

def vol_cone_chart(vol_cone_list):
    """
    Area chart showing percentile bands with current RV overlaid as markers.
    Expects list of dicts: [{'window': 10, 'p10': 12.0, 'current': 14.5...}, ...]
    """
    if not vol_cone_list:
        return ""
        
    df = pd.DataFrame(vol_cone_list)
    if df.empty:
        return ""
        
    df = df.sort_values('window')
    x = df['window']
    
    fig = go.Figure()
    
    # Percentile bands
    fig.add_trace(go.Scatter(
        x=x, y=df['p90'], mode='lines', line=dict(width=0), showlegend=False
    ))
    fig.add_trace(go.Scatter(
        x=x, y=df['p10'], mode='lines', line=dict(width=0),
        fill='tonexty', fillcolor='rgba(255, 152, 0, 0.2)', name='10th-90th Percentile'
    ))
    
    fig.add_trace(go.Scatter(
        x=x, y=df['p75'], mode='lines', line=dict(width=0), showlegend=False
    ))
    fig.add_trace(go.Scatter(
        x=x, y=df['p25'], mode='lines', line=dict(width=0),
        fill='tonexty', fillcolor='rgba(255, 152, 0, 0.4)', name='25th-75th Percentile'
    ))
    
    # 50th percentile (Median)
    fig.add_trace(go.Scatter(
        x=x, y=df['p50'], mode='lines', line=dict(color='rgba(255,255,255,0.5)', dash='dash'), name='Median'
    ))
    
    # Current
    fig.add_trace(go.Scatter(
        x=x, y=df['current'], mode='lines+markers', 
        line=dict(color='#00E676', width=3), 
        marker=dict(size=10, symbol='diamond'),
        name='Current RV'
    ))
    
    fig.update_layout(
        title="SPY Volatility Cone",
        xaxis_title="Lookback Window (Days)",
        yaxis_title="Realized Volatility (Annualized)",
        template='plotly_dark',
        height=500
    )
    
    return _to_html(fig)

def rv_iv_comparison_chart(tickers_data):
    """
    Grouped bar chart: RV(20d) vs IV for each tracked ticker.
    """
    data = []
    
    for symbol, info in tickers_data.items():
        if symbol == "SPY" or symbol in config.TRACKED_TICKERS:
            rv_20 = info.get('realized_vol', {}).get(20, {}).get('cc')
            iv_current = None
            # Need to reverse engineer current IV from spread if not stored explicitly
            spread = info.get('rv_iv_spread')
            if rv_20 is not None and spread is not None:
                iv_current = (rv_20 * 100.0) + spread
                
            if rv_20 is not None and iv_current is not None:
                data.append({"Ticker": symbol, "Type": "RV (20d)", "Volatility": rv_20 * 100.0})
                data.append({"Ticker": symbol, "Type": "IV", "Volatility": iv_current})
                
    if not data:
        return ""
        
    df = pd.DataFrame(data)
    
    fig = px.bar(df, x="Ticker", y="Volatility", color="Type", barmode="group",
                 title="Realized (20d) vs Implied Volatility",
                 color_discrete_map={"RV (20d)": "#1E88E5", "IV": "#FFC107"},
                 template='plotly_dark')
                 
    return _to_html(fig)

def sector_heatmap(tickers_data):
    """
    Heatmap of IV rank across all sector ETFs.
    """
    sectors = ["XLF", "XLE", "XLK", "XLV", "XLI", "XLP", "XLU", "XLRE", "XLC", "XLB", "XLY"]
    data = []
    
    for s in sectors:
        info = tickers_data.get(s, {})
        iv_rank = info.get('iv_rank')
        if iv_rank is not None:
            data.append({"Sector": s, "IV Rank": iv_rank})
            
    if not data:
        return ""
        
    df = pd.DataFrame(data)
    # create grid
    # just a simple 1D heatmap
    
    fig = go.Figure(data=go.Heatmap(
        z=[df['IV Rank'].values],
        x=df['Sector'].values,
        y=["IV Rank"],
        colorscale='RdYlGn',
        reversescale=True, # High rank is Red (Rich/Fear)
        zmin=0, zmax=100
    ))
    
    fig.update_layout(
        title="Sector IV Rank Heatmap",
        template='plotly_dark',
        height=300
    )
    
    return _to_html(fig)

def correlation_matrix_chart(corr_data):
    """
    Heatmap of cross-asset correlations.
    corr_data = nested dict
    """
    if not corr_data:
        return ""
        
    # convert nested dict to DataFrame
    df = pd.DataFrame(corr_data)
    
    # Ensure ordered matching
    cols = list(df.columns)
    
    fig = go.Figure(data=go.Heatmap(
        z=df.values,
        x=cols,
        y=df.index,
        colorscale='RdBu',
        zmin=-1, zmax=1
    ))
    
    fig.update_layout(
        title="Cross-Asset Correlations (60d)",
        template='plotly_dark',
        height=400,
        width=400
    )
    
    return _to_html(fig)


# =====================================================================
# Feature 2: Per-Ticker IV Term Structure Chart
# =====================================================================
def iv_term_structure_chart(iv_ts_data):
    """
    Line chart showing IV by expiration for flagged tickers.
    iv_ts_data = dict: {'SPY': [{'expiration': ..., 'avg_iv': ...}, ...], ...}
    """
    if not iv_ts_data:
        return ""
    
    fig = go.Figure()
    
    colors = ['#00E676', '#FFC107', '#FF5722', '#2196F3', '#9C27B0']
    
    for i, (ticker, ts_list) in enumerate(iv_ts_data.items()):
        if not ts_list:
            continue
        exps = [d['expiration'] for d in ts_list]
        ivs = [d['avg_iv'] for d in ts_list if d['avg_iv'] is not None]
        exps = exps[:len(ivs)]
        
        if not ivs:
            continue
            
        color = colors[i % len(colors)]
        fig.add_trace(go.Scatter(
            x=exps, y=ivs, mode='lines+markers',
            name=ticker, line=dict(color=color, width=2),
            marker=dict(size=6)
        ))
    
    fig.update_layout(
        title="IV Term Structure by Expiration",
        xaxis_title="Expiration Date",
        yaxis_title="Average IV (%)",
        template='plotly_dark',
        height=450
    )
    
    return _to_html(fig)


# =====================================================================
# Feature 4: Max Pain / OI Concentration Chart
# =====================================================================
def max_pain_chart(max_pain_data):
    """
    Bar chart showing OI by strike with max pain level marked.
    max_pain_data = dict for a single ticker: {'max_pain_strike': 580, 'oi_by_strike': [...]}
    """
    if not max_pain_data:
        return ""
    
    fig = go.Figure()
    
    for ticker, mp in max_pain_data.items():
        if not mp or 'oi_by_strike' not in mp:
            continue
            
        oi_data = mp['oi_by_strike']
        strikes = [d['strike'] for d in oi_data]
        call_oi = [d['call_oi'] for d in oi_data]
        put_oi = [d['put_oi'] for d in oi_data]
        max_pain_strike = mp['max_pain_strike']
        
        fig.add_trace(go.Bar(x=strikes, y=call_oi, name=f'{ticker} Call OI', marker_color='#00E676', opacity=0.7))
        fig.add_trace(go.Bar(x=strikes, y=put_oi, name=f'{ticker} Put OI', marker_color='#F44336', opacity=0.7))
        
        # Max pain line
        fig.add_vline(x=max_pain_strike, line_dash="dash", line_color="#FFC107", line_width=2,
                      annotation_text=f"Max Pain: ${max_pain_strike:.0f}",
                      annotation_position="top left",
                      annotation_font_color="#FFC107")
    
    fig.update_layout(
        title="Open Interest by Strike & Max Pain",
        xaxis_title="Strike Price",
        yaxis_title="Open Interest",
        barmode='group',
        template='plotly_dark',
        height=500
    )
    
    return _to_html(fig)


# =====================================================================
# Feature 5: VRP Time Series Chart
# =====================================================================
def vrp_timeseries_chart(vrp_data):
    """
    Line chart of rolling VRP (IV - RV spread) over time.
    vrp_data = dict: {'SPY': [{'date': ..., 'rv': ..., 'iv': ..., 'vrp': ...}, ...]}
    """
    if not vrp_data:
        return ""
    
    fig = go.Figure()
    has_data = False
    
    for ticker, ts in vrp_data.items():
        if not ts:
            continue
        has_data = True
        dates = [d['date'] for d in ts]
        ivs = [d['iv'] for d in ts]
        rvs = [d['rv'] for d in ts]
        vrps = [d['vrp'] for d in ts]
        
        fig.add_trace(go.Scatter(x=dates, y=ivs, mode='lines', name=f'{ticker} IV', line=dict(color='#FFC107')))
        fig.add_trace(go.Scatter(x=dates, y=rvs, mode='lines', name=f'{ticker} RV', line=dict(color='#2196F3')))
        fig.add_trace(go.Scatter(x=dates, y=vrps, mode='lines', name=f'{ticker} VRP', 
                                 line=dict(color='#9C27B0', dash='dot'), fill='tozeroy',
                                 fillcolor='rgba(156, 39, 176, 0.15)'))
    
    if not has_data:
        return "<p style='color:#9E9E9E; text-align:center;'>VRP data will accumulate after multiple daily runs. Currently insufficient history.</p>"
    
    fig.add_hline(y=0, line_dash="dash", line_color="rgba(255,255,255,0.3)")
    
    fig.update_layout(
        title="Volatility Risk Premium (IV − RV) Time Series",
        xaxis_title="Date",
        yaxis_title="Volatility (%)",
        template='plotly_dark',
        height=450
    )
    
    return _to_html(fig)

