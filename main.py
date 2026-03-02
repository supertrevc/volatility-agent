import argparse
import logging
import uuid
import time
from datetime import datetime
import sys
import os

from config import TRACKED_TICKERS
from data import db
from compute import pipeline
from llm import synthesizer
from report import builder

# Configure logging
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(f"logs/agent_{datetime.now().strftime('%Y%m%d')}.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("VolatilityAgent")

def main():
    parser = argparse.ArgumentParser(description="Volatility Analysis Agent")
    parser.add_argument("--type", choices=["daily", "weekly", "premarket"], default="daily",
                        help="Type of report to run")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run pipeline without LLM call (uses placeholder narrative)")
    parser.add_argument("--ticker", type=str, default=None,
                        help="Run for a single ticker only")
    
    args = parser.parse_args()
    
    # Generate unique run ID
    run_id = str(uuid.uuid4())
    logger.info(f"=== Starting Run {run_id} ({args.type}) ===")
    
    start_time = time.time()
    
    # Temporarily override TICKERS if single ticker mode
    original_tickers = TRACKED_TICKERS.copy()
    if args.ticker:
        # Hacky config override for this run
        import config
        config.TRACKED_TICKERS = [args.ticker.upper()]
        logger.info(f"Running in single-ticker mode for {args.ticker.upper()}")
        
    try:
        # 1. Run Analysis Pipeline
        metrics = pipeline.run_pipeline(run_id, args.type)
        
        # 2. LLM Synthesis
        if args.dry_run:
            logger.info("Dry run requested. Skipping LLM synthesis.")
            narrative = "**Dry Run Mode**\\n\\n[LLM synthesis skipped. Review metrics below.]"
        else:
            narrative = synthesizer.generate_narrative(metrics)
            
        # 3. Report Generation
        report_path = builder.build_report(metrics, narrative, run_id)
        
        # 4. Save History
        db.save_run(run_id, args.type, "SUCCESS", report_path)
        
        logger.info(f"=== Run {run_id} Completed in {time.time() - start_time:.2f}s ===")
        sys.exit(0)
        
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        db.save_run(run_id, args.type, f"FAILED: {str(e)}", "")
        sys.exit(1)
    finally:
        # Restore config if changed
        if args.ticker:
            import config
            config.TRACKED_TICKERS = original_tickers

if __name__ == "__main__":
    main()
