import os

# Tickers to analyze
TRACKED_TICKERS = [
    "SPY", "QQQ", "IWM", "DIA",          # Major index ETFs
    "XLF", "XLE", "XLK", "XLV", "XLI",   # Sector ETFs
    "XLP", "XLU", "XLRE", "XLC", "XLB", "XLY"
]

# Assets for cross-asset correlation
CROSS_ASSET_TICKERS = ["SPY", "TLT", "GLD", "UUP"]  # UUP as DXY proxy

# Individual stocks to monitor for upcoming earnings (vol catalysts)
EARNINGS_WATCH_TICKERS = [
    # Mega-cap tech (market movers)
    "AAPL", "MSFT", "NVDA", "AMZN", "TSLA", "META", "GOOGL", "AVGO",
    "AMD", "CRM", "ORCL", "INTC", "ADBE", "NFLX", "UBER", "SHOP",
    
    # Semiconductors (vol-sensitive, supply chain bellwethers)
    "TSM", "QCOM", "MU", "MRVL", "KLAC", "LRCX", "AMAT", "ARM",
    
    # Financials (rate-sensitive, earnings movers)
    "JPM", "GS", "BAC", "MS", "WFC", "C", "SCHW", "BLK", "AXP",
    
    # Healthcare / Biotech (FDA catalysts, binary events)
    "UNH", "JNJ", "LLY", "PFE", "ABBV", "MRK", "BMY", "GILD",
    "MRNA", "BIIB", "REGN", "VRTX",
    
    # Energy (geopolitical vol, commodity-linked)
    "XOM", "CVX", "COP", "SLB", "OXY", "HAL", "DVN", "EOG",
    
    # Consumer / Retail (sentiment and spending indicators)
    "WMT", "COST", "HD", "TGT", "NKE", "MCD", "SBUX", "LOW",
    
    # Industrials / Defense (macro bellwethers, gov spending)
    "BA", "CAT", "DE", "LMT", "RTX", "GE", "HON", "UPS", "FDX",
    
    # Telecom / Media
    "DIS", "CMCSA", "T", "VZ", "PARA",
    
    # EV / Clean Energy (high vol, momentum-driven)
    "RIVN", "LCID", "ENPH", "FSLR", "NIO",
    
    # High-vol / Meme / Momentum (outsized options activity)
    "GME", "PLTR", "COIN", "MARA", "SOFI", "HOOD", "RBLX",
    "SNAP", "ROKU", "DKNG", "SQ", "AFRM",
    
    # REITs / Rate-sensitive
    "O", "AMT", "SPG", "VICI",
    
    # Commodities-adjacent
    "NEM", "FCX", "AA", "CLF",
]

# VIX term structure symbols
VIX_SYMBOLS = ["^VIX", "^VIX9D", "^VIX3M", "^VIX6M", "^VIX1Y"]

# Settings for Volatility Calculations
VOL_WINDOWS = [10, 20, 30, 60, 90]  # Days for realized vol calculation
IV_LOOKBACK_DAYS = 252              # 1 trading year for IV rank/percentile
GARCH_DIVERGENCE_THRESHOLD = 2.0    # Standard deviations for flagging RV-IV divergence

# Database and Output Paths
DB_PATH = "data/volatility.db"
OUTPUT_DIR = "output/"

# LLM Configuration (Local Qwen model via Ollama)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "https://ollama.tcollette.com/api/generate")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:27b")

# Cloudflare Access (for Ollama tunnel authentication)
CF_ACCESS_CLIENT_ID = os.environ.get("CF_ACCESS_CLIENT_ID", "")
CF_ACCESS_CLIENT_SECRET = os.environ.get("CF_ACCESS_CLIENT_SECRET", "")

# API Keys
FRED_API_KEY = os.environ.get("FRED_API_KEY", None)

# Reporting
REPORT_TIMEZONE = "US/Eastern"

# Volatility Regime Thresholds (VIX levels)
VOL_REGIME_LOW = 15
VOL_REGIME_ELEVATED = 20
VOL_REGIME_HIGH = 25
VOL_REGIME_EXTREME = 30

# UI/Report Color Scheme
VOL_COLORS = {
    "low": "#4CAF50",
    "elevated": "#FFC107",
    "high": "#FF9800",
    "extreme": "#F44336"
}
