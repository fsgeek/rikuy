"""JSON extraction from LLM responses."""

import json
import re


def extract_json_array(response_text: str) -> tuple[list | None, str]:
    """Extract a JSON array from an LLM response.

    Tries fenced code blocks first, then bare arrays.

    Returns:
        (parsed_list, remaining_text) if found
        (None, full_text) if no JSON array found
    """
    if not response_text:
        return None, ""

    # Try fenced code block first
    json_match = re.search(r'```json\s*\n(.*?)\n```', response_text, re.DOTALL)
    if json_match:
        json_str = json_match.group(1).strip()
        after_block = response_text[json_match.end():].strip()
    else:
        # Try bare JSON array
        json_match = re.search(r'(\[\s*\{.*?\}\s*\])', response_text, re.DOTALL)
        if json_match:
            json_str = json_match.group(1).strip()
            after_block = response_text[json_match.end():].strip()
        else:
            return None, response_text

    try:
        parsed = json.loads(json_str)
        if isinstance(parsed, list):
            return parsed, after_block
    except json.JSONDecodeError:
        # Try to recover truncated arrays (hit max_tokens mid-JSON)
        recovered = _recover_truncated_array(json_str)
        if recovered is not None:
            return recovered, after_block

    return None, response_text


def _recover_truncated_array(json_str: str) -> list | None:
    """Try to recover a JSON array truncated by max_tokens.

    Strategy: find the last complete object (ends with '}') and close the array.
    """
    json_str = json_str.rstrip()

    # If it doesn't start like an array, give up
    if not json_str.lstrip().startswith('['):
        return None

    # Find the last complete object boundary
    last_brace = json_str.rfind('}')
    if last_brace < 0:
        return None

    # Take everything up to and including the last }, close the array
    candidate = json_str[:last_brace + 1].rstrip().rstrip(',') + '\n]'

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, list) and len(parsed) > 0:
            return parsed
    except json.JSONDecodeError:
        pass

    return None


def extract_json_object(response_text: str) -> tuple[dict | None, str]:
    """Extract a JSON object from an LLM response.

    Returns:
        (parsed_dict, remaining_text) if found
        (None, full_text) if no JSON object found
    """
    if not response_text:
        return None, ""

    # Try fenced code block first
    json_match = re.search(r'```json\s*\n(.*?)\n```', response_text, re.DOTALL)
    if json_match:
        json_str = json_match.group(1).strip()
        after_block = response_text[json_match.end():].strip()
    else:
        # Try bare JSON object
        json_match = re.search(r'(\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})', response_text, re.DOTALL)
        if json_match:
            json_str = json_match.group(1).strip()
            after_block = response_text[json_match.end():].strip()
        else:
            return None, response_text

    try:
        parsed = json.loads(json_str)
        if isinstance(parsed, dict):
            return parsed, after_block
    except json.JSONDecodeError:
        pass

    return None, response_text
