import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


def _setup_env(monkeypatch, tmp_path: Path, backend_mode: str) -> TestClient:
    monkeypatch.setenv("STORAGE_BACKEND", backend_mode)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "api_test.db"))
    monkeypatch.delenv("WISPR_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    return TestClient(app)


def test_home_health_staff_and_transcribe_zero_key(monkeypatch, tmp_path: Path):
    client = _setup_env(monkeypatch, tmp_path, "sqlite")

    home = client.get("/")
    assert home.status_code == 200
    assert "Bolo Hisaab" in home.text
    assert home.headers.get("cache-control") == "no-cache"

    css = client.get("/static/style.css")
    assert css.status_code == 200
    assert css.headers.get("cache-control") == "no-cache"

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["storage"] == "sqlite"
    assert health["wispr_configured"] is False
    assert health["llm_configured"] is False

    staff = client.get("/api/staff").json()["staff"]
    assert [s["name"] for s in staff] == ["Ramesh", "Sunita", "Sunil"]

    tr = client.post("/api/transcribe", files={"file": ("test.webm", b"00", "audio/webm")})
    assert tr.status_code == 503
    assert "key not set" in tr.json()["message"].lower()


@pytest.mark.parametrize("backend_mode", ["sqlite", "client"])
def test_turn_lifecycle_ledger_undo_and_reset_parity(monkeypatch, tmp_path: Path, backend_mode: str):
    client = _setup_env(monkeypatch, tmp_path, backend_mode)
    client_ledger = None

    health = client.get("/api/health").json()
    assert health["storage"] == backend_mode

    # 1. Speak full-day leave -> confirm read-back
    req1 = {"utterance": "रमेश ने कल छुट्टी ली", "source": "voice", "today": "2026-11-28"}
    if backend_mode == "client":
        req1["ledger"] = client_ledger
    t1 = client.post("/api/turn", json=req1).json()
    assert t1["state"] == "confirm"
    assert t1["normalized_text"] == "ramesh ne kal chhutti li"
    if backend_mode == "client":
        client_ledger = t1["ledger"]
        assert client_ledger is not None

    # 2. Confirm -> breakdown + 4-lang worker messages
    req2 = {
        "utterance": "Haan",
        "source": "voice",
        "today": "2026-11-28",
        "pending": t1["pending"],
    }
    if backend_mode == "client":
        req2["ledger"] = client_ledger
    t2 = client.post("/api/turn", json=req2).json()
    assert t2["state"] == "idle"
    assert t2["saved_entries"][0]["amount"] == 800
    assert len(t2["worker_messages"]) == 1
    assert set(t2["worker_messages"][0]["variants"].keys()) == {"hi", "mr", "pa", "en"}
    if backend_mode == "client":
        client_ledger = t2["ledger"]
        assert len(client_ledger["entries"]) == 1

    # 3. Verify ledger refresh in both modes
    if backend_mode == "sqlite":
        ledger = client.get("/api/ledger?month=2026-11").json()
    else:
        ledger = client.post(
            "/api/ledger",
            json={"month": "2026-11", "ledger": client_ledger},
        ).json()
        assert "ledger" in ledger
    assert len(ledger["entries"]) == 1
    assert ledger["entries"][0]["raw_transcript"] == "रमेश ने कल छुट्टी ली"
    ramesh_bd = next(b for b in ledger["breakdowns"] if b["staff_name"] == "Ramesh")
    assert ramesh_bd["net_payable"] == 23200

    # 4. Undo -> confirm -> restored net payable
    req3 = {"utterance": "Last wala hata do", "source": "voice", "today": "2026-11-28"}
    if backend_mode == "client":
        req3["ledger"] = client_ledger
    t3 = client.post("/api/turn", json=req3).json()
    assert t3["state"] == "confirm_undo"

    req4 = {
        "utterance": "Haan",
        "source": "voice",
        "today": "2026-11-28",
        "pending": t3["pending"],
    }
    if backend_mode == "client":
        req4["ledger"] = t3.get("ledger") or client_ledger
    t4 = client.post("/api/turn", json=req4).json()
    assert t4["state"] == "idle"
    assert t4["card"]["type"] == "undo_done"
    assert t4["card"]["breakdowns"][0]["net_payable"] == 24000
    if backend_mode == "client":
        client_ledger = t4["ledger"]

    # 5. Reset demo ledger
    reset_resp = client.post("/api/reset").json()
    assert reset_resp["status"] == "reset"
    assert [s["name"] for s in reset_resp["staff"]] == ["Ramesh", "Sunita", "Sunil"]
    if backend_mode == "client":
        assert reset_resp["ledger"]["entries"] == []
    else:
        after_reset = client.get("/api/ledger?month=2026-11").json()
        assert after_reset["entries"] == []


def test_post_ledger_client_seed_when_empty(monkeypatch, tmp_path: Path):
    client = _setup_env(monkeypatch, tmp_path, "client")
    resp = client.post("/api/ledger", json={"month": "2026-11", "ledger": None})
    assert resp.status_code == 200
    data = resp.json()
    assert [s["name"] for s in data["staff"]] == ["Ramesh", "Sunita", "Sunil"]
    assert data["entries"] == []
    assert [s["name"] for s in data["ledger"]["staff"]] == ["Ramesh", "Sunita", "Sunil"]


def test_pwa_assets_manifest_sw_and_icons(monkeypatch, tmp_path: Path):
    client = _setup_env(monkeypatch, tmp_path, "sqlite")

    manifest_resp = client.get("/manifest.json")
    assert manifest_resp.status_code == 200
    manifest = manifest_resp.json()
    assert manifest["id"] == "/"
    assert manifest["start_url"] == "/"
    assert manifest["scope"] == "/"
    assert manifest["display"] == "standalone"
    icons = {(i["src"], i["sizes"], i["type"]) for i in manifest["icons"]}
    assert ("/static/icons/icon-192.png", "192x192", "image/png") in icons
    assert ("/static/icons/icon-512.png", "512x512", "image/png") in icons

    sw_resp = client.get("/sw.js")
    assert sw_resp.status_code == 200
    assert "javascript" in sw_resp.headers.get("content-type", "").lower()
    assert "no-cache" in sw_resp.headers.get("cache-control", "").lower()
    assert "skipWaiting" in sw_resp.text
    assert "clients.claim" in sw_resp.text

    for icon_path in (
        "/static/icons/icon-192.png",
        "/static/icons/icon-512.png",
        "/static/icons/apple-touch-icon.png",
    ):
        icon_resp = client.get(icon_path)
        assert icon_resp.status_code == 200
        assert icon_resp.headers.get("content-type", "").lower() == "image/png"
        assert icon_resp.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_vercel_entrypoint_defaults_to_client_storage(monkeypatch):
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    module = importlib.reload(importlib.import_module("api.index"))
    client = TestClient(module.app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["storage"] == "client"
