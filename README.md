# Volatility Analysis Agent

A local, AI-powered system for market volatility monitoring, analysis, and automated report generation. Powered by pure Python analytics and a locally hosted Qwen 3.5 27B model for narrative synthesis.

## Architecture Pipeline

```text
[Data Ingestion] ---> [Computation Engine] ---> [LLM Synthesis] ---> [Report Output]
   yfinance              arch (GARCH)              Qwen 3.5 27B        HTML / Jinja2
   CBOE (fallback)       statsmodels (Hurst)       via Ollama          Plotly Charts
   FRED                  pandas/numpy                                  Markdown 
```

## Prerequisites
- Python 3.10+
- A C compiler and TA-Lib C library (optional, for TA-Lib python wrapper if desired)
- [Ollama](https://ollama.ai/) installed locally
- The Qwen 3.5 27B model pulled in Ollama (`ollama pull qwen3.5:27b`)
- Optional: FRED API key for macroeconomic data (`export FRED_API_KEY="your_key"`)

## Installation

1. Clone the repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Initialize the SQLite database:
   ```bash
   python setup_db.py
   ```

## Quick Start (Dry Run)

Test the ingestion and computation pipeline *without* calling the LLM:
```bash
python main.py --dry-run
```
Reports land in the `output/` directory.

## Automated Scheduling (Cron)

You can schedule reports to run daily using `cron` on Linux/macOS. Edit your crontab (`crontab -e`):

```bash
# Daily post-close report at 4:30 PM ET (21:30 UTC)
30 21 * * 1-5 cd /path/to/volatility-agent && python main.py >> logs/daily.log 2>&1

# Optional pre-market at 7:00 AM ET (12:00 UTC)
0 12 * * 1-5 cd /path/to/volatility-agent && python main.py --type premarket >> logs/premarket.log 2>&1

# Optional Friday weekly deep dive at 6:00 PM ET (23:00 UTC)
0 23 * * 5 cd /path/to/volatility-agent && python main.py --type weekly >> logs/weekly.log 2>&1
```

## Configuration

Adjust settings like tracked tickers, volatility calculation windows, and thresholds in `config.py`.

## Troubleshooting

- **yfinance rate limits:** The pipeline includes exponential backoff retries. If continuously blocked, try rotating IPs or running less frequently.
- **Ollama Timeout:** The 27B model requires ~16GB of VRAM. If generations timeout (120s limit), switch to a smaller quant or update `config.OLLAMA_MODEL` to `qwen3.5:14b`. 
- **Missing Data:** If variables print as "N/A" in the report, check the logs. The system uses graceful degradation and will continue building the report if an API fails.

## Disclaimer
This report is machine-generated analysis and does not constitute investment advice.
