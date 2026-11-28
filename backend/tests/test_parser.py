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
