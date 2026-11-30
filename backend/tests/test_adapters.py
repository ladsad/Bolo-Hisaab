import asyncio
from datetime import date
from unittest.mock import MagicMock

from backend.app import llm, speech_proxy
from backend.app.messages import build_worker_message_bundle
from backend.app.models import LedgerEntry
from backend.app.payroll import compute_salary_breakdown, format_rupees
from backend.app.store import DEFAULT_DEMO_STAFF


def test_format_rupees_indian_grouping():
    assert format_rupees(125000) == "1,25,000"
    assert format_rupees(-2500) == "-2,500"
    assert format_rupees(123.5) == "123.50"


def test_worker_messages_half_leave_and_advance_and_undo():
    staff = DEFAULT_DEMO_STAFF[1]  # Sunita
    today = date(2026, 11, 28)

    half_entry = LedgerEntry(
        id="e1",
        staff_id=staff.id,
        staff_name=staff.name,
        entry_type="half_leave",
        entry_date="2026-11-28",
        amount=133,
    )
    bd_half = compute_salary_breakdown(staff, [half_entry], "2026-11")
    bundle_half = build_worker_message_bundle(staff, half_entry, bd_half, today)
    assert "आधे दिन" in bundle_half.variants["hi"].text
    assert "अर्ध्या दिवसाची" in bundle_half.variants["mr"].text
    assert bundle_half.variants["pa"].label == "ਪੰਜਾਬੀ"
    assert bundle_half.variants["pa"].tts_lang == "pa-IN"
    assert "ਅੱਧੇ ਦਿਨ" in bundle_half.variants["pa"].text
    assert "half-day leave" in bundle_half.variants["en"].text

    adv_entry = LedgerEntry(
        id="e2",
        staff_id=staff.id,
        staff_name=staff.name,
        entry_type="advance",
        entry_date="2026-11-29",
        amount=2500,
    )
    bd_adv = compute_salary_breakdown(staff, [adv_entry], "2026-11")
    bundle_adv = build_worker_message_bundle(staff, adv_entry, bd_adv, today)
    assert "₹1,500" in bundle_adv.variants["hi"].text
    assert "₹1,500" in bundle_adv.variants["mr"].text
    assert "₹1,500" in bundle_adv.variants["pa"].text
    assert "carries forward" in bundle_adv.variants["en"].text

    bundle_undo = build_worker_message_bundle(staff, adv_entry, bd_adv, today, is_undo=True)
    assert "हटा दी गई" in bundle_undo.variants["hi"].text
    assert "रद्द केली" in bundle_undo.variants["mr"].text
    assert "ਹਟਾ ਦਿੱਤੀ ਗਈ" in bundle_undo.variants["pa"].text
    assert "cancelled" in bundle_undo.variants["en"].text


def test_llm_and_wispr_adapters_zero_key_and_mocked(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("WISPR_API_KEY", raising=False)

    assert llm.is_llm_configured() is False
    assert llm.extract_with_llm("test", DEFAULT_DEMO_STAFF) is None
    assert speech_proxy.is_wispr_configured() is False
    res_unset = asyncio.run(speech_proxy.transcribe_via_wispr(b"00"))
    assert res_unset["configured"] is False

    # Placeholder keys still count as unconfigured
    monkeypatch.setenv("LLM_API_KEY", "your-llm-api-key-here")
    monkeypatch.setenv("WISPR_API_KEY", "your-wispr-api-key-here")
    assert llm.is_llm_configured() is False
    assert speech_proxy.is_wispr_configured() is False

    # Local Ollama URL counts as configured without API key
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    assert llm.is_llm_configured() is True

    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": '{"intent": "full_leave", "staff_name": "Ramesh", '
                    '"date_text": "kal", "amount": null}'
                }
            }
        ]
    }
    mock_client = MagicMock()
    mock_client.__enter__.return_value.post.return_value = mock_resp
    monkeypatch.setattr(llm.httpx, "Client", lambda timeout=8.0: mock_client)

    parsed = llm.extract_with_llm("Ramesh kal chhutti", DEFAULT_DEMO_STAFF)
    assert parsed == {
        "intent": "full_leave",
        "staff_name": "Ramesh",
        "date_text": "kal",
        "amount": None,
    }
