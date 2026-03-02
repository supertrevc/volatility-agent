import requests
import json
import logging
import sys
import os

# Add parent dir to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

logger = logging.getLogger(__name__)


def call_ollama(prompt, model=None, temperature=0.3, max_tokens=2000):
    """
    POST to Ollama's /api/chat endpoint.
    Uses the chat API which properly separates thinking from response content
    for Qwen models. Non-streaming for reliability through Cloudflare tunnel.
    """
    # Use /api/chat instead of /api/generate for proper thinking/response separation
    base_url = config.OLLAMA_URL.replace('/api/generate', '/api/chat')
    
    if not model:
        model = config.OLLAMA_MODEL
        
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ],
        "stream": False,
        "think": False,  # Disable Qwen thinking mode — output goes to content, not thinking
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens
        }
    }
    
    logger.info(f"Calling Ollama at {base_url} with model {model}")
    
    try:
        headers = {}
        if config.CF_ACCESS_CLIENT_ID and config.CF_ACCESS_CLIENT_SECRET:
            headers["CF-Access-Client-Id"] = config.CF_ACCESS_CLIENT_ID
            headers["CF-Access-Client-Secret"] = config.CF_ACCESS_CLIENT_SECRET

        response = requests.post(base_url, json=payload, headers=headers, timeout=300)
        response.raise_for_status()
        
        data = response.json()
        
        # /api/chat returns: { "message": { "role": "assistant", "content": "..." } }
        # For Qwen thinking models, the thinking is properly excluded from content
        message = data.get('message', {})
        narrative = message.get('content', '')
        
        # If content is empty, the model may have only produced thinking
        # Check if there's a thinking field at the message level
        if not narrative:
            thinking = message.get('thinking', '') or data.get('thinking', '')
            if thinking:
                logger.info("Chat response content empty — falling back to thinking field")
                narrative = thinking
        
        if not narrative:
            logger.warning("Ollama returned empty response. Full response keys: %s, message keys: %s",
                          list(data.keys()), list(message.keys()) if message else 'N/A')
        
        logger.info(f"Ollama returned {len(narrative)} characters of narrative text")
        return narrative.strip()
        
    except requests.exceptions.Timeout:
        logger.error(f"Ollama request timed out after 300s.")
        return "[LLM unavailable — narrative synthesis skipped due to timeout. Review metrics directly.]"
    except requests.exceptions.ConnectionError:
        logger.error(f"Could not connect to Ollama at {base_url}.")
        return "[LLM unavailable — connection failed. Is Ollama running? Review metrics directly.]"
    except Exception as e:
        logger.error(f"Error calling Ollama: {e}")
        return f"[LLM generation failed: {str(e)}. Review metrics directly.]"

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Testing Ollama connection...")
    res = call_ollama("Respond with the word SUCCESS if you can read this.", max_tokens=10)
    print(f"Ollama says: {res}")
