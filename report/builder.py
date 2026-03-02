import os
import json
import logging
import markdown
from datetime import datetime
from jinja2 import Environment, FileSystemLoader

# Add parent dir to path so we can import config
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from report import charts

logger = logging.getLogger(__name__)

def build_report(metrics_dict: dict, narrative: str, run_id: str) -> str:
    """
    Generates all charts, renders the Jinja2 template, 
    writes HTML file to OUTPUT_DIR.
    Returns the file path of the generated HTML report.
    """
    logger.info("Building final HTML report...")
    
    # 1. Generate Charts (original + new)
    chart_htmls = {}
    
    try:
        chart_htmls['vix_term_structure'] = charts.vix_term_structure_chart(metrics_dict.get('vix_dashboard', {}))
        chart_htmls['vol_cone'] = charts.vol_cone_chart(metrics_dict.get('vol_cone', []))
        chart_htmls['rv_iv_bar'] = charts.rv_iv_comparison_chart(metrics_dict.get('tickers', {}))
        chart_htmls['sector_heatmap'] = charts.sector_heatmap(metrics_dict.get('tickers', {}))
        chart_htmls['correlations'] = charts.correlation_matrix_chart(metrics_dict.get('cross_asset_correlations', {}))
        
        # Feature 2: IV Term Structure chart for flagged tickers
        flagged = metrics_dict.get('flagged_tickers', [])
        iv_ts_for_chart = {}
        for tkr in (flagged if flagged else ['SPY']):
            tkr_data = metrics_dict.get('tickers', {}).get(tkr, {})
            iv_ts = tkr_data.get('iv_term_structure', [])
            if iv_ts:
                iv_ts_for_chart[tkr] = iv_ts
        chart_htmls['iv_term_structure'] = charts.iv_term_structure_chart(iv_ts_for_chart)
        
        # Feature 4: Max Pain chart
        chart_htmls['max_pain'] = charts.max_pain_chart(metrics_dict.get('max_pain', {}))
        
        # Feature 5: VRP time series chart
        chart_htmls['vrp_timeseries'] = charts.vrp_timeseries_chart(metrics_dict.get('vrp_timeseries', {}))
        
    except Exception as e:
        logger.error(f"Error generating charts: {e}")
        
    # 2. Render Narrative Markdown to HTML
    narrative_html = markdown.markdown(narrative)
    
    # 3. Setup Jinja Env
    template_dir = os.path.dirname(os.path.abspath(__file__))
    env = Environment(loader=FileSystemLoader(template_dir))
    
    try:
        template = env.get_template('template.html')
    except Exception as e:
        logger.error(f"Could not load template.html: {e}")
        return ""
        
    # 4. Render HTML
    now = datetime.now()
    date_str = metrics_dict.get("date", now.strftime('%Y-%m-%d'))
    time_str = now.strftime('%H:%M:%S')
    
    html_out = template.render(
        date=date_str,
        time_now=time_str,
        timezone=config.REPORT_TIMEZONE,
        run_id=run_id,
        metrics=metrics_dict,
        narrative_html=narrative_html,
        charts=chart_htmls
    )
    
    # 5. Save Files
    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', config.OUTPUT_DIR))
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    run_type = "daily"
    base_filename = f"vol_report_{date_str}_{run_type}"
    
    html_path = os.path.join(output_dir, f"{base_filename}.html")
    md_path = os.path.join(output_dir, f"{base_filename}.md")
    json_path = os.path.join(output_dir, f"{base_filename}_metrics.json")
    
    # Write HTML
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_out)
        
    # Write MD archival
    with open(md_path, "w", encoding="utf-8") as f:
        md_content = f"# Volatility Report {date_str}\n\n## Narrative\n{narrative}\n\n## Raw Metrics Dump\nCheck SQLite or JSON for details."
        f.write(md_content)
        
    # Write JSON metrics (serialize safely)
    def json_default(obj):
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        if hasattr(obj, 'item'):
            return obj.item()
        return str(obj)
    
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(metrics_dict, f, indent=2, default=json_default)
        
    logger.info(f"Report saved successfully to {html_path}")
    
    return html_path
