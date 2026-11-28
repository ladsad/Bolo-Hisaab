"""Benchmark Bolo Hisaab rule parser against backend/tests/cases.yaml."""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.parser import parse_utterance  # noqa: E402
from backend.app.store import DEFAULT_DEMO_STAFF  # noqa: E402

CASES_FILE = ROOT_DIR / "backend" / "tests" / "cases.yaml"


def _evaluate_case(case: dict, today: date) -> tuple[bool, str]:
    result = parse_utterance(case["utterance"], DEFAULT_DEMO_STAFF, today)
    exp = case["expected"]

    if "batch_count" in exp:
        if len(result.clauses) != exp["batch_count"]:
            return False, f"expected {exp['batch_count']} clauses, got {len(result.clauses)}"
        c0, c1 = result.clauses[0], result.clauses[1]
        if c0.intent != exp["first_intent"]:
            return False, f"clause0 intent {c0.intent!r} != {exp['first_intent']!r}"
        if not (c0.staff_match.matched and c0.staff_match.matched.name == exp["first_staff"]):
            return False, f"clause0 staff mismatch (norm={c0.normalized_text!r})"
        if c1.intent != exp["second_intent"]:
            return False, f"clause1 intent {c1.intent!r} != {exp['second_intent']!r}"
        if "second_staff" in exp:
            if not (c1.staff_match.matched and c1.staff_match.matched.name == exp["second_staff"]):
                return False, f"clause1 staff mismatch (norm={c1.normalized_text!r})"
        if "second_ambiguous" in exp:
            got = sorted(m.name for m in c1.staff_match.ambiguous)
            if got != sorted(exp["second_ambiguous"]):
                return False, f"clause1 ambiguous {got} != {exp['second_ambiguous']}"
        if "second_amount" in exp and c1.amount != exp["second_amount"]:
            return False, f"clause1 amount {c1.amount!r} != {exp['second_amount']!r}"
        return True, ""

    clause = result.clauses[0]
    if clause.intent != exp["intent"]:
        return False, f"intent {clause.intent!r} != {exp['intent']!r} (norm={clause.normalized_text!r})"

    if "staff" in exp:
        if exp["staff"] is None:
            if clause.staff_match.matched is not None:
                return False, f"expected staff=None, got {clause.staff_match.matched.name!r}"
        else:
            if clause.staff_match.matched is None or clause.staff_match.matched.name != exp["staff"]:
                got_name = clause.staff_match.matched.name if clause.staff_match.matched else None
                return False, f"staff {got_name!r} != {exp['staff']!r} (norm={clause.normalized_text!r})"

    if "ambiguous" in exp:
        got = sorted(m.name for m in clause.staff_match.ambiguous)
        if got != sorted(exp["ambiguous"]):
            return False, f"ambiguous {got} != {exp['ambiguous']}"

    if "unknown_staff" in exp and clause.staff_match.unknown_name != exp["unknown_staff"]:
        return False, f"unknown_staff {clause.staff_match.unknown_name!r} != {exp['unknown_staff']!r}"

    if "amount" in exp and clause.amount != exp["amount"]:
        return False, f"amount {clause.amount!r} != {exp['amount']!r} (norm={clause.normalized_text!r})"

    if "date" in exp:
        if clause.parsed_date is None or clause.parsed_date.resolved.isoformat() != exp["date"]:
            got_date = clause.parsed_date.resolved.isoformat() if clause.parsed_date else None
            return False, f"date {got_date!r} != {exp['date']!r}"

    if "date_inferred_today" in exp:
        if clause.parsed_date is None or clause.parsed_date.inferred_today is not exp["date_inferred_today"]:
            return False, "date_inferred_today mismatch"

    return True, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Bolo Hisaab rule parser on cases.yaml")
    parser.add_argument("--min-accuracy", type=float, default=95.0, help="Minimum pass rate percentage")
    parser.add_argument(
        "--github-summary",
        action="store_true",
        help="Append Markdown report to $GITHUB_STEP_SUMMARY when running in GitHub Actions",
    )
    args = parser.parse_args()

    data = yaml.safe_load(CASES_FILE.read_text(encoding="utf-8"))
    today = date.fromisoformat(data["today"])
    cases = data["cases"]

    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    failures: list[tuple[str, str, str]] = []

    for case in cases:
        cat = case.get("category", "uncategorized")
        ok, reason = _evaluate_case(case, today)
        stats[cat][1] += 1
        if ok:
            stats[cat][0] += 1
        else:
            failures.append((case["id"], case["utterance"], reason))

    total_passed = sum(v[0] for v in stats.values())
    total_cases = sum(v[1] for v in stats.values())
    accuracy = (total_passed / total_cases * 100.0) if total_cases else 0.0

    lines = [
        "### Bolo Hisaab Parser Benchmark (`backend/tests/cases.yaml`)",
        "",
        "| Category | Passed | Total | Accuracy |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cat in sorted(stats):
        p, t = stats[cat]
        pct = (p / t * 100.0) if t else 0.0
        lines.append(f"| `{cat}` | {p} | {t} | {pct:.1f}% |")
    lines.append(f"| **Total** | **{total_passed}** | **{total_cases}** | **{accuracy:.1f}%** |")

    report = "\n".join(lines)
    print(report)

    if failures:
        print("\nFailures:")
        for cid, utt, reason in failures:
            print(f"  - [{cid}] {utt!r} -> {reason}")

    if args.github_summary:
        summary_path = os.getenv("GITHUB_STEP_SUMMARY")
        if summary_path:
            with open(summary_path, "a", encoding="utf-8") as fh:
                fh.write(report + "\n")

    if accuracy < args.min_accuracy:
        msg = f"\nERROR: Accuracy {accuracy:.1f}% is below threshold {args.min_accuracy:.1f}%"
        print(msg, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
