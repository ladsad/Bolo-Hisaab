from __future__ import annotations

import os
from typing import Any

import httpx


def is_wispr_configured() -> bool:
    key = os.getenv("WISPR_API_KEY", "").strip()
    return bool(key and not key.startswith("your-"))


async def transcribe_via_wispr(audio_bytes: bytes, content_type: str = "audio/webm") -> dict[str, Any]:
    """Optional server-side proxy for Wispr speech-to-text when WISPR_API_KEY is set."""
    if not is_wispr_configured():
        return {
            "configured": False,
            "transcript": "",
            "message": "Wispr API key not set — using browser Web Speech API.",
        }

    api_key = os.getenv("WISPR_API_KEY", "").strip()
    api_url = os.getenv("WISPR_API_URL", "https://api.wisprflow.ai/v1/transcribe").strip()
    headers = {"Authorization": f"Bearer {api_key}"}
    files = {"file": ("recording.webm", audio_bytes, content_type)}

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(api_url, headers=headers, files=files)
        resp.raise_for_status()
        payload = resp.json()
        transcript = payload.get("text") or payload.get("transcript") or ""
        return {
            "configured": True,
            "transcript": transcript,
            "provider": "wispr",
        }
