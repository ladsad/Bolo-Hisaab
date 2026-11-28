from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app


def test_end_to_end_http_api(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "api_test.db"))
    monkeypatch.delenv("WISPR_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)

    client = TestClient(app)

    # 1. Main web screen loads with zero keys
    home = client.get("/")
    assert home.status_code == 200
    assert "Bolo Hisaab" in home.text

    # 2. Health reports zero-key safe defaults
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["wispr_configured"] is False
    assert health["llm_configured"] is False

    # 3. Preloaded demo staff
    staff = client.get("/api/staff").json()["staff"]
    assert [s["name"] for s in staff] == ["Ramesh", "Sunita", "Sunil"]

    # 4. Optional Wispr route degrades cleanly with "key not set"
    tr = client.post("/api/transcribe", files={"file": ("test.webm", b"00", "audio/webm")})
    assert tr.status_code == 503
    assert "not set" in tr.json()["message"].lower()

    # 5. Full turn cycle: speak -> read-back confirm -> breakdown + 3-lang worker message
    t1 = client.post(
        "/api/turn",
        json={"utterance": "Ramesh ne kal chhutti li", "source": "voice", "today": "2026-11-28"},
    ).json()
    assert t1["state"] == "confirm"

    t2 = client.post(
        "/api/turn",
        json={
            "utterance": "Haan",
            "source": "voice",
            "today": "2026-11-28",
            "pending": t1["pending"],
        },
    ).json()
    assert t2["state"] == "idle"
    assert t2["saved_entries"][0]["amount"] == 800
    assert len(t2["worker_messages"]) == 1
    assert set(t2["worker_messages"][0]["variants"].keys()) == {"hi", "mr", "en"}

    # 6. Ledger reflects saved entry and raw transcript
    ledger = client.get("/api/ledger?month=2026-11").json()
    assert len(ledger["entries"]) == 1
    assert ledger["entries"][0]["raw_transcript"] == "Ramesh ne kal chhutti li"
    ramesh_bd = next(b for b in ledger["breakdowns"] if b["staff_name"] == "Ramesh")
    assert ramesh_bd["net_payable"] == 23200
