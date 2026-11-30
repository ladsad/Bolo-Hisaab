"""Zero-key end-to-end HTTP smoke test for a running Bolo Hisaab instance."""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from typing import Any


def _request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def _json_post(base_url: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(payload or {}).encode("utf-8")
    status, text = _request(
        f"{base_url}{path}",
        method="POST",
        body=data,
        headers={"Content-Type": "application/json"},
    )
    assert status == 200, f"POST {path} failed with HTTP {status}: {text}"
    return json.loads(text)


def _wait_for_health(base_url: str, timeout_s: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    last_err = ""
    while time.monotonic() < deadline:
        try:
            status, text = _request(f"{base_url}/api/health")
            if status == 200:
                return json.loads(text)
            last_err = f"HTTP {status}: {text}"
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.5)
    raise RuntimeError(f"Service did not become healthy within {timeout_s}s: {last_err}")


def main() -> int:
    base_url = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
    today = "2026-11-28"

    # 1. Health check (zero-key flags)
    health = _wait_for_health(base_url)
    assert health["status"] == "ok", f"Unexpected health status: {health}"
    assert health["wispr_configured"] is False, f"Expected wispr_configured=False, got {health}"
    assert health["llm_configured"] is False, f"Expected llm_configured=False, got {health}"
    print(f"[PASS] /api/health -> {health}")

    # 2. Main page renders Bolo Hisaab UI
    status, html = _request(f"{base_url}/")
    assert status == 200 and "Bolo Hisaab" in html, f"GET / unexpected: status={status}"
    print("[PASS] GET / renders Bolo Hisaab UI")

    # 3. /api/transcribe returns friendly 503 without WISPR_API_KEY
    boundary = f"----BoloHisaab{uuid.uuid4().hex}"
    multipart_body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="test.webm"\r\n'
        "Content-Type: audio/webm\r\n\r\n"
        "00\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    tr_status, tr_text = _request(
        f"{base_url}/api/transcribe",
        method="POST",
        body=multipart_body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert tr_status == 503, f"Expected 503 from /api/transcribe, got {tr_status}: {tr_text}"
    tr_json = json.loads(tr_text)
    assert "not set" in tr_json.get("message", "").lower(), f"Unexpected transcribe message: {tr_json}"
    print("[PASS] POST /api/transcribe -> 503 graceful zero-key message")

    # 4. Reset demo state before running multi-turn flow
    reset_init = _json_post(base_url, "/api/reset")
    assert reset_init["status"] == "reset"

    # 5a. Ramesh full leave -> confirm -> breakdown + 4-lang worker messages
    t1 = _json_post(
        base_url,
        "/api/turn",
        {"utterance": "Ramesh ne kal chhutti li", "source": "voice", "today": today},
    )
    assert t1["state"] == "confirm", f"Expected confirm, got {t1}"
    t2 = _json_post(
        base_url,
        "/api/turn",
        {"utterance": "Haan", "source": "voice", "today": today, "pending": t1["pending"]},
    )
    assert t2["state"] == "idle", f"Expected idle, got {t2}"
    assert t2["card"]["breakdowns"][0]["net_payable"] == 23200
    assert set(t2["worker_messages"][0]["variants"].keys()) == {"hi", "mr", "pa", "en"}
    print("[PASS] Turn 1-2: Ramesh leave confirmed -> net_payable=23200 + 4-lang voice note")

    # 5b. Sunita 2,500 advance -> confirm -> 1,000 recovery + 1,500 carry-forward
    t3 = _json_post(
        base_url,
        "/api/turn",
        {"utterance": "Sunita ko dhai hazaar advance diya", "source": "voice", "today": today},
    )
    assert t3["state"] == "confirm", f"Expected confirm, got {t3}"
    t4 = _json_post(
        base_url,
        "/api/turn",
        {"utterance": "Haan", "source": "voice", "today": today, "pending": t3["pending"]},
    )
    assert t4["state"] == "idle"
    sunita_bd = t4["card"]["breakdowns"][0]
    assert sunita_bd["advance_recovery"] == 1000, f"Unexpected recovery: {sunita_bd}"
    assert sunita_bd["advance_carry_forward"] == 1500, f"Unexpected carry-forward: {sunita_bd}"
    assert sunita_bd["net_payable"] == 7000
    print("[PASS] Turn 3-4: Sunita ₹2,500 advance -> ₹1,000 recovery + ₹1,500 carry-forward")

    # 5c. Undo last entry -> confirm -> restored
    t5 = _json_post(
        base_url,
        "/api/turn",
        {"utterance": "Last wala hata do", "source": "voice", "today": today},
    )
    assert t5["state"] == "confirm_undo", f"Expected confirm_undo, got {t5}"
    t6 = _json_post(
        base_url,
        "/api/turn",
        {"utterance": "Haan", "source": "voice", "today": today, "pending": t5["pending"]},
    )
    assert t6["state"] == "idle"
    assert t6["card"]["type"] == "undo_done"
    assert t6["card"]["breakdowns"][0]["net_payable"] == 8000
    print("[PASS] Turn 5-6: Undo confirmed -> Sunita net_payable restored to 8000")

    # 6. Reset demo ledger cleanly
    reset_final = _json_post(base_url, "/api/reset")
    assert reset_final["status"] == "reset"
    print("[PASS] POST /api/reset -> clean demo ledger")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
