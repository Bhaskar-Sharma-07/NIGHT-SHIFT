"""OpenAI-compatible LLM client wrapper with budget tracking and safety checks."""

import json
import os
import time
from typing import Any
import requests

from agents.tools.safety import redact_secrets


def _call_llm_api(
    system_prompt: str, user_prompt: str, max_tokens: int
) -> tuple[str, int]:
    """Execute raw HTTP POST request to OpenAI-compatible chat completions endpoint."""
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "")
    model = os.getenv("LLM_MODEL", "gpt-4o")

    url = f"{base_url}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": 0.2,
    }

    response = None
    for attempt in range(3):
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=30)
            if res.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2**attempt)
                continue
            res.raise_for_status()
            response = res
            break
        except requests.RequestException as err:
            if attempt == 2:
                raise RuntimeError(f"LLM API request failed after 3 attempts: {err}") from err
            time.sleep(2**attempt)

    if response is None:
        raise RuntimeError("LLM API request failed to yield response.")

    data = response.json()
    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    total_tokens = usage.get("total_tokens", len(content) // 4)
    return str(content), int(total_tokens)


def _clean_json_text(text: str) -> str:
    """Extract clean JSON text by stripping markdown code block fences."""
    cleaned = text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return cleaned.strip()


def complete_json(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 800,
    max_budget_usd: float = 2.0,
) -> dict[str, Any]:
    """Request completion from LLM and parse response as JSON.

    Redacts secrets prior to sending, enforces JSON parsing with 1 retry,
    and tracks budget.

    Raises:
        RuntimeError: If budget is exceeded or request/JSON repair fails.
    """
    safe_sys = redact_secrets(system_prompt)
    safe_user = redact_secrets(user_prompt)

    raw_text, tokens_used = _call_llm_api(safe_sys, safe_user, max_tokens)
    estimated_cost = (tokens_used / 1000.0) * 0.002
    if estimated_cost > max_budget_usd:
        raise RuntimeError(
            f"Estimated cost ${estimated_cost:.4f} exceeds max budget ${max_budget_usd:.2f}"
        )

    try:
        return json.loads(_clean_json_text(raw_text))
    except (json.JSONDecodeError, ValueError):
        repair_user = (
            f"{safe_user}\n\nIMPORTANT: Your previous output was not valid JSON. "
            "Respond ONLY with valid JSON and no markdown formatting."
        )
        re_text, extra_tokens = _call_llm_api(safe_sys, repair_user, max_tokens)
        total_tokens = tokens_used + extra_tokens
        if ((total_tokens / 1000.0) * 0.002) > max_budget_usd:
            raise RuntimeError("Budget exceeded during JSON repair retry.")
        try:
            return json.loads(_clean_json_text(re_text))
        except (json.JSONDecodeError, ValueError) as err:
            raise RuntimeError("Failed to parse valid JSON from LLM after retry.") from err
