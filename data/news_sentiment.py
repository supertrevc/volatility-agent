import logging
import feedparser
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# Free Yahoo finance and Reuters RSS feeds
RSS_FEEDS = [
    "https://feeds.finance.yahoo.com/rss/2.0/headline?s=SPY",
    "https://feeds.finance.yahoo.com/rss/2.0/headline?s=QQQ",
    # Reuters Top News
    "http://feeds.reuters.com/reuters/topNews",
    # Reuters Business News
    "http://feeds.reuters.com/reuters/businessNews"
]

def fetch_rss_sentiment():
    """
    Parse RSS feeds, extract headlines, and score sentiment using VADER.
    Returns a list of dicts with headline info and scores.
    """
    logger.info("Fetching and scoring RSS news sentiment...")
    
    analyzer = SentimentIntensityAnalyzer()
    scored_headlines = []
    
    # We only care about recent news (last 24-48 hours)
    now = datetime.now()
    two_days_ago = now - timedelta(days=2)
    
    for feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            source = "Reuters" if "reuters" in feed_url.lower() else "Yahoo Finance"
            
            for entry in feed.entries:
                headline = entry.title
                
                # Try to parse published date
                published = now # default
                if hasattr(entry, 'published_parsed') and entry.published_parsed:
                    published = datetime(*entry.published_parsed[:6])
                elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                    published = datetime(*entry.updated_parsed[:6])
                    
                # Skip old news
                if published < two_days_ago:
                    continue
                    
                score = analyzer.polarity_scores(headline)
                
                scored_headlines.append({
                    "date": published.strftime('%Y-%m-%d %H:%M:%S'),
                    "source": source,
                    "headline": headline,
                    "sentiment_score": score['compound']
                })
                
        except Exception as e:
            logger.error(f"Failed to crawl RSS feed {feed_url}: {e}")
            
    return scored_headlines

def aggregate_daily_sentiment(headlines):
    """
    Compute mean compound score and classify sentiment.
    Returns dict with summary metrics.
    """
    if not headlines:
        return {
            "score": 0.0,
            "classification": "neutral (no data)",
            "top_headlines": [],
            "count": 0
        }
        
    scores = [h['sentiment_score'] for h in headlines]
    mean_score = sum(scores) / len(scores)
    
    # Simple thresholds
    if mean_score > 0.1:
        classification = "bullish"
    elif mean_score < -0.1:
        classification = "bearish"
    else:
        classification = "neutral"
        
    # Sort to find most extreme headlines
    headlines_sorted = sorted(headlines, key=lambda x: x['sentiment_score'])
    
    top_bearish = headlines_sorted[:3] if len(headlines_sorted) >= 3 else headlines_sorted
    top_bullish = headlines_sorted[-3:] if len(headlines_sorted) >= 3 else headlines_sorted
    top_bullish.reverse() # Highest first
    
    top_headlines = [h['headline'] for h in top_bullish] + [h['headline'] for h in top_bearish]
    # filter duplicates uniquely preserving order
    unique_headlines = list(dict.fromkeys(top_headlines))
    
    return {
        "score": round(mean_score, 3),
        "classification": classification,
        "top_headlines": unique_headlines[:5], # Take top 5 overall most opinionated
        "count": len(headlines)
    }

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    headlines = fetch_rss_sentiment()
    print(f"Fetched {len(headlines)} headlines.")
    agg = aggregate_daily_sentiment(headlines)
    print(f"Aggregated Sentiment: {agg}")
