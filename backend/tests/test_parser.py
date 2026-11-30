from datetime import date
from pathlib import Path

import pytest
import yaml

from backend.app.parser import parse_utterance
from backend.app.store import DEFAULT_DEMO_STAFF

CASES_FILE = Path(__file__).parent / "cases.yaml"
_DATA = yaml.safe_load(CASES_FILE.read_text(encoding="utf-8"))
_TODAY = date.fromisoformat(_DATA["today"])
_CASES = _DATA["cases"]


@pytest.mark.parametrize("case", _CASES, ids=[c["id"] for c in _CASES])
def test_spoken_case(case: dict):
    result = parse_utterance(case["utterance"], DEFAULT_DEMO_STAFF, _TODAY)
    exp = case["expected"]

    if "batch_count" in exp:
        assert len(result.clauses) == exp["batch_count"]
        c0, c1 = result.clauses[0], result.clauses[1]
        assert c0.intent == exp["first_intent"]
        assert c0.staff_match.matched and c0.staff_match.matched.name == exp["first_staff"]
        assert c1.intent == exp["second_intent"]
        if "second_staff" in exp:
            assert c1.staff_match.matched and c1.staff_match.matched.name == exp["second_staff"]
        if "second_ambiguous" in exp:
            got = sorted(m.name for m in c1.staff_match.ambiguous)
            assert got == sorted(exp["second_ambiguous"])
        if "second_amount" in exp:
            assert c1.amount == exp["second_amount"]
        return

    clause = result.clauses[0]
    assert clause.intent == exp["intent"], f"Got {clause.intent}, norm={clause.normalized_text!r}"

    if "staff" in exp:
        if exp["staff"] is None:
            assert clause.staff_match.matched is None
        else:
            assert clause.staff_match.matched is not None, f"No staff matched for {clause.normalized_text!r}"
            assert clause.staff_match.matched.name == exp["staff"]

    if "ambiguous" in exp:
        got = sorted(m.name for m in clause.staff_match.ambiguous)
        assert got == sorted(exp["ambiguous"])

    if "unknown_staff" in exp:
        assert clause.staff_match.unknown_name == exp["unknown_staff"]

    if "amount" in exp:
        assert clause.amount == exp["amount"], f"Got {clause.amount}, norm={clause.normalized_text!r}"

    if "date" in exp:
        assert clause.parsed_date is not None
        assert clause.parsed_date.resolved.isoformat() == exp["date"]

    if "date_inferred_today" in exp:
        assert clause.parsed_date is not None
        assert clause.parsed_date.inferred_today is exp["date_inferred_today"]


@pytest.mark.parametrize(
    ("utterance", "expected_date"),
    [
        ("रमेश ने 14 सितंबर को छुट्टी ली", "2026-09-14"),
        ("रमेश ने 14 नवंबर को छुट्टी ली", "2026-11-14"),
        ("रमेश ने 14 नवम्बर को छुट्टी ली", "2026-11-14"),
        ("रमेश ने 14 दिसंबर को छुट्टी ली", "2026-12-14"),
        ("रमेश ने 14 दिसम्बर को छुट्टी ली", "2026-12-14"),
        ("रमेश ने 14 मई को छुट्टी ली", "2026-05-14"),
        ("रमेश ने 14 जून को छुट्टी ली", "2026-06-14"),
        ("रमेश ने 14 अक्टूबर को छुट्टी ली", "2026-10-14"),
        ("रमेश ने 14 ऑक्टूबर को छुट्टी ली", "2026-10-14"),
        ("Ramesh took leave on 14th november 2026", "2026-11-14"),
        ("Ramesh took leave on 1st dec", "2026-12-01"),
        ("Ramesh took leave on 2nd nov", "2026-11-02"),
        ("Ramesh took leave on 3rd dec", "2026-12-03"),
        ("Ramesh took leave nov 25th", "2026-11-25"),
        ("Ramesh ne 25/11/2026 ko chhutti li", "2026-11-25"),
        ("Ramesh ne 25/11/26 ko chhutti li", "2026-11-25"),
        ("Ramesh ne 25-11 ko chhutti li", "2026-11-25"),
        ("Ramesh ne 25-11-2026 ko chhutti li", "2026-11-25"),
        ("Ramesh ne pandrah tareekh ko chhutti li", "2026-11-15"),
        ("Ramesh ne bees november ko chhutti li", "2026-11-20"),
    ],
)
def test_explicit_date_variants(utterance: str, expected_date: str):
    result = parse_utterance(utterance, DEFAULT_DEMO_STAFF, _TODAY)
    clause = result.clauses[0]
    assert clause.parsed_date is not None
    assert clause.parsed_date.resolved.isoformat() == expected_date
    assert clause.parsed_date.inferred_today is False


def test_invalid_numeric_date_falls_back_to_today():
    result = parse_utterance("Ramesh ne 32/13 ko chhutti li", DEFAULT_DEMO_STAFF, _TODAY)
    clause = result.clauses[0]
    assert clause.parsed_date is not None
    assert clause.parsed_date.resolved == _TODAY
    assert clause.parsed_date.inferred_today is True


def test_mai_pronoun_not_treated_as_may():
    result = parse_utterance("mai aaj chhutti par hu", DEFAULT_DEMO_STAFF, _TODAY)
    clause = result.clauses[0]
    assert clause.parsed_date is not None
    assert clause.parsed_date.resolved == _TODAY
    assert clause.parsed_date.inferred_today is False


@pytest.mark.parametrize(
    ("utterance", "expected_date", "expected_amount", "expected_inferred"),
    [
        ("on 14th November gave Sunita 2000 advance", "2026-11-14", 2000, False),
        ("Sunita ko 25/11/2026 ko 1500 advance diya", "2026-11-25", 1500, False),
        ("Sunita ko 15th November 2000 advance diya", "2026-11-15", 2000, False),
        ("Sunita ko 14th November ko advance diya", "2026-11-14", None, False),
        ("Sunita ko 2500 advance diya", "2026-11-28", 2500, True),
    ],
)
def test_date_does_not_leak_into_amount(
    utterance: str,
    expected_date: str,
    expected_amount: int | None,
    expected_inferred: bool,
):
    result = parse_utterance(utterance, DEFAULT_DEMO_STAFF, _TODAY)
    clause = result.clauses[0]
    assert clause.parsed_date is not None
    assert clause.parsed_date.resolved.isoformat() == expected_date
    assert clause.parsed_date.inferred_today is expected_inferred
    assert clause.amount == expected_amount
