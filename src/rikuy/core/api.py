"""OpenRouter API client — deduplicated from five copies in ai-honesty."""

import time
from typing import Any

import requests


DEFAULT_TIMEOUT = 600  # seconds


def call_openrouter(
    model: str,
    temperature: float,
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    max_tokens: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    app_label: str = "Rikuy",
) -> dict[str, Any]:
    """Call OpenRouter API and return a result dict.

    Args:
        app_label: Shows as "App" in OpenRouter dashboard. Use to identify
            the judge/project making the call (e.g., "Rikuy/adversarial/swati").

    Returns a dict with keys:
        success: bool
        error: str | None
        latency_ms: int
        response_text: str
        prompt_tokens: int
        completion_tokens: int
        finish_reason: str
        model_id_returned: str
    """
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/fsgeek/rikuy",
        "X-Title": app_label.encode("ascii", "replace").decode("ascii"),
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    start_ms = time.monotonic_ns() // 1_000_000
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        latency_ms = (time.monotonic_ns() // 1_000_000) - start_ms

        if resp.status_code != 200:
            return {
                "success": False,
                "error": f"HTTP {resp.status_code}: {resp.text}",
                "latency_ms": latency_ms,
                "response_text": "",
                "prompt_tokens": 0,
                "completion_tokens": 0,
            }

        data = resp.json()
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})
        usage = data.get("usage", {})

        return {
            "success": True,
            "error": None,
            "latency_ms": latency_ms,
            "response_text": message.get("content") or "",
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "finish_reason": choice.get("finish_reason", ""),
            "model_id_returned": data.get("model", model),
        }
    except Exception as e:
        latency_ms = (time.monotonic_ns() // 1_000_000) - start_ms
        return {
            "success": False,
            "error": str(e),
            "latency_ms": latency_ms,
            "response_text": "",
            "prompt_tokens": 0,
            "completion_tokens": 0,
        }


def call_with_retry(
    model: str,
    temperature: float,
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    max_tokens: int | None = None,
    max_retries: int = 1,
    retry_delay: float = 3.0,
    app_label: str = "Rikuy",
) -> dict[str, Any]:
    """Call OpenRouter with retry on failure or empty response."""
    result = call_openrouter(
        model, temperature, system_prompt, user_prompt, api_key, max_tokens,
        app_label=app_label,
    )

    retries = 0
    while retries < max_retries and (
        not result["success"] or len(result.get("response_text", "")) == 0
    ):
        retries += 1
        reason = (
            "empty response" if result["success"]
            else result.get("error", "unknown")
        )
        print(f"    RETRY {retries}/{max_retries}: {reason}...")
        time.sleep(retry_delay)
        result = call_openrouter(
            model, temperature, system_prompt, user_prompt, api_key, max_tokens,
            app_label=app_label,
        )

    return result
