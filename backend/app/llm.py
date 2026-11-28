from __future__ import annotations

import json
import os
from typing import Any, Optional

import httpx

from .models import StaffMember


def is_llm_configured() -> bool:
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if api_key and not api_key.startswith("your-"):
        return True
    # Allow local keyless OpenAI-compatible runtimes (e.g., Ollama / llama.cpp) if explicitly pointed
    local_hosts = ("localhost", "127.0.0.1", "ollama", "host.docker.internal")
    if base_url and any(host in base_url for host in local_hosts):
        return True
    return False


def extract_with_llm(utterance: str, staff_list: list[StaffMember]) -> Optional[dict[str, Any]]:
    """Optional extraction-only fallback via an OpenAI-compatible chat completions endpoint.

    Never computes salary arithmetic and never bypasses user read-back confirmation.
    Returns None immediately when no LLM endpoint/key is configured.
    """
    if not is_llm_configured():
        return None

    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "local").strip() or "local"
    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    staff_names = ", ".join(f"{s.name} ({s.role})" for s in staff_list)
    system_prompt = (
        "You extract structured salary-tracker commands from Indian Hinglish/Hindi/English speech. "
        f"Known staff: {staff_names}. "
        "Return ONLY valid JSON with keys: "
        '{"intent": "full_leave|half_leave|advance|undo|summary|unknown", '
        '"staff_name": string|null, "date_text": string|null, "amount": integer|null}. '
        "Understand Indian numbers (dedh sau=150, dhai hazaar=2500, sawa do sau=225, paune teen sau=275)."
    )

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": utterance},
        ],
    }

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            data = json.loads(content)
            if isinstance(data, dict):
                return data
    except Exception:
        return None
    return None
