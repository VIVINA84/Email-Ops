"""
Utility functions for Email Campaign Automation Agents
"""

import json
import os
from typing import Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

def get_default_llm_config(model: str = "gpt-4o-mini", temperature: float = 0.7) -> Dict[str, Any]:
    """Get default LLM configuration."""
    return {
        "model": model,
        "api_key": os.getenv("OPENAI_API_KEY"),
        "temperature": temperature,
    }

def extract_json_from_response(response: str) -> Dict[str, Any]:
    """
    Extract JSON from AI response with robust parsing.

    Args:
        response: Raw AI response text

    Returns:
        Parsed JSON dictionary

    Raises:
        ValueError: If JSON cannot be extracted
    """
    response = response.strip()

    # Try to find JSON in code blocks
    json_markers = ["```json", "```"]
    for marker in json_markers:
        if marker in response:
            start = response.find(marker) + len(marker)
            end = response.find("```", start)
            if end == -1:
                end = len(response)
            json_str = response[start:end].strip()
            try:
                return json.loads(json_str)
            except json.JSONDecodeError:
                continue

    # Try to find JSON by brackets
    if "{" in response:
        start = response.find("{")
        end = response.rfind("}") + 1
        json_str = response[start:end]
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            pass

    # Last resort: try parsing the whole response
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        raise ValueError(f"Could not extract valid JSON from response: {response[:200]}...")

def safe_json_parse(response: str, default: Dict[str, Any]) -> Dict[str, Any]:
    """
    Safely parse JSON with fallback to default.

    Args:
        response: AI response to parse
        default: Default dictionary to return on failure

    Returns:
        Parsed JSON or default
    """
    try:
        return extract_json_from_response(response)
    except ValueError:
        return default

def validate_config(config: Dict[str, Any]) -> bool:
    """Validate LLM configuration has required fields."""
    required = ["model", "api_key"]
    return all(key in config for key in required)

def get_env_var(key: str, default: Optional[str] = None) -> str:
    """Get environment variable with optional default."""
    return os.getenv(key, default)

# Common constants
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TEMPERATURE = 0.7
MAX_CONSECUTIVE_REPLIES = 5
