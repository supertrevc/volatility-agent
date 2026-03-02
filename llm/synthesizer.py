import logging
import re
from llm import prompts, client

logger = logging.getLogger(__name__)

def generate_narrative(metrics_dict: dict) -> str:
    """
    Calls format format_metrics_for_prompt(), then call_ollama(). 
    Returns the narrative text string.
    Adds a post-processing step for hallucination warnings.
    """
    logger.info("Generating narrative synthesis via Ollama...")
    
    # 1. Format the metrics into the prompt template
    prompt_text = prompts.format_metrics_for_prompt(metrics_dict)
    
    # 2. Call local LLM
    narrative = client.call_ollama(prompt_text)
    
    # 3. Post-Process (simple hallucination check)
    # Check if narrative contains obvious hallucinated percentage numbers
    # Extract all numbers like "12.3%" or "12.3"
    llm_numbers = set(re.findall(r'\\b\\d+\\.\\d+%?\\b', narrative))
    
    # Extract basic numbers from the prompt string as well
    prompt_numbers = set(re.findall(r'\\b\\d+\\.\\d+%?\\b', prompt_text))
    
    # If the LLM produces numbers that don't exist in the prompt at all
    # It might be hallucinating unless it did some internal math.
    suspicious = llm_numbers - prompt_numbers
    if suspicious:
        logger.warning(f"Possible hallucination detected. LLM generated numbers not in prompt: {suspicious}")
        narrative += f"\\n\\n> **System Warning**: The LLM may have generated numbers not found in the raw context metrics {suspicious}. Please verify."

    return narrative
