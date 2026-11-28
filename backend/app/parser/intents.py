from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Optional

from ..models import StaffMember
from .dates import ParsedDate, extract_date
from .names import StaffMatchResult, match_staff
from .normalize import normalize_utterance
from .numbers import extract_amount

IntentType = Literal[
    "full_leave",
    "half_leave",
    "advance",
    "undo",
    "summary",
    "yes",
    "no",
    "add_staff",
    "cancel",
    "noise",
    "unknown",
]

_YES_PATTERN = re.compile(
    r"\b(?:haan|ji\s+haan|sahi(?:\s+hai)?|theek(?:\s+hai)?|yes|yep|yeah|ok|okay|bilkul|confirm|pakka|kar\s*do|kardo|save|ho)\b"
)
_NO_PATTERN = re.compile(
    r"\b(?:nahi|na|no|nope|galat(?:\s+hai)?|wrong|nako|mat\s+karo|change|badlo)\b"
)
_CANCEL_PATTERN = re.compile(r"\b(?:cancel|chhodo|chodo|ruko|band\s+karo|abort)\b")
_UNDO_PATTERN = re.compile(
    r"\b(?:undo|last\s+(?:wala\s+)?(?:hatao?|delete|cancel|remove)|(?:hatao?|delete)\s+last|wapas\s+lo|galti\s+se\s+(?:likh|ho)|delete\s+previous)\b"
)
_SUMMARY_PATTERN = re.compile(
    r"\b(?:hisaab|kitna\s+(?:bacha|dena|baaki|baki|kata|advance)|kitni\s+chhutti|kitne\s+din|"
    r"baaki\s+salary|salary\s+(?:batao|kitni|kitna|kiti)|summary|balance|status|who\s+owes|"
    r"kaun\s+(?:baaki|advance)|kis\s+par|sabka\s+hisaab|batao)\b"
)
_INTERROGATIVE_SUMMARY_RE = re.compile(r"\b(?:kitna|kitni|kitne|kiti|kaun|kis|kiska|who)\b")
_SUMMARY_TOPIC_RE = re.compile(r"\b(?:hisaab|baaki|bacha|bachi|dena|salary|advance|chhutti|kata|owes)\b")
_ADD_STAFF_PATTERN = re.compile(r"\b(?:naya\s+staff|add\s+staff|staff\s+jod|jodna\s+hai|naye\s+staff)\b")
_HALF_LEAVE_PATTERN = re.compile(r"\b(?:aadha|half(?:\s*-?\s*day)?|0\.5)\b")
_FULL_LEAVE_PATTERN = re.compile(
    r"\b(?:chhutti|leave|absent|off|nahi\s+aaya|nahi\s+aayi|nahi\s+aaye|nahi\s+aayega|nahi\s+aayegi|"
    r"ghetli|ghetla|nahi\s+aali|nahi\s+aala|aali\s+nahi|aala\s+nahi|poora\s+din|full(?:\s*-?\s*day)?)\b"
)
_ADVANCE_PATTERN = re.compile(
    r"\b(?:advance|loan|paisa\s+diya|paise\s+diye|rupaye\s+diye|rupaye\s+diya|"
    r"diya|diye|dila|dili|dile|de\s+diya|le\s+gaya|le\s+gayi|manga|dena\s+hai)\b"
)

_FILLER_ONLY = {"um", "umm", "uh", "uhh", "hmm", "hm", "aaa", "aa", "hello", "hi", "hey", "test", "testing"}


@dataclass
class ParsedClause:
    intent: IntentType
    staff_match: StaffMatchResult = field(default_factory=StaffMatchResult)
    parsed_date: Optional[ParsedDate] = None
    amount: Optional[int] = None
    normalized_text: str = ""
    raw_clause: str = ""
    confidence: float = 0.0


@dataclass
class ParseResult:
    clauses: list[ParsedClause] = field(default_factory=list)
    normalized_text: str = ""
    raw_text: str = ""
    is_batch: bool = False


def is_noise(raw_text: str, normalized_text: str) -> bool:
    if not normalized_text or len(normalized_text) < 2:
        return True
    tokens = re.findall(r"[a-z0-9]+", normalized_text)
    if not tokens:
        return True
    if all(t in _FILLER_ONLY for t in tokens):
        return True
    # Keep valid 1-word answers like "haan", "no", "500", "sunita"
    if len(tokens) == 1 and len(tokens[0]) <= 1 and not tokens[0].isdigit():
        return True
    return False


def detect_yes_no(normalized_text: str) -> Optional[Literal["yes", "no", "cancel"]]:
    if _CANCEL_PATTERN.search(normalized_text):
        return "cancel"
    has_no = bool(_NO_PATTERN.search(normalized_text))
    has_yes = bool(_YES_PATTERN.search(normalized_text))
    # Guard against "nahi aaya" (absence) being treated as "no"
    if has_no and re.search(r"\bnahi\s+(?:aaya|aayi|aaye|aayega|aayegi)\b", normalized_text):
        has_no = False
    if has_no:
        return "no"
    if has_yes:
        return "yes"
    return None


def _has_entry_action(clause: str) -> bool:
    return bool(
        _FULL_LEAVE_PATTERN.search(clause)
        or _HALF_LEAVE_PATTERN.search(clause)
        or _ADVANCE_PATTERN.search(clause)
    )


def split_multi_entries(normalized_text: str, staff_list: list[StaffMember]) -> list[str]:
    """Split compound utterances into separate entry clauses only when each side is an action."""
    if not re.search(r"\b(?:aur|and|aani)\b|;|,", normalized_text):
        return [normalized_text]

    parts = [p.strip() for p in re.split(r"\s+\b(?:aur|and|aani)\b\s+|;|,", normalized_text) if p.strip()]
    if len(parts) <= 1:
        return [normalized_text]

    # Only treat as multi-entry if at least 2 parts look like independent entries
    action_parts = 0
    for p in parts:
        m = match_staff(p, staff_list)
        if _has_entry_action(p) and (m.matched or m.ambiguous or m.unknown_name):
            action_parts += 1
        elif _has_entry_action(p) and extract_amount(p) is not None:
            action_parts += 1

    if action_parts >= 2:
        return parts
    return [normalized_text]


def _classify_clause(
    clause_norm: str,
    raw_clause: str,
    staff_list: list[StaffMember],
    today: date,
) -> ParsedClause:
    if is_noise(raw_clause, clause_norm):
        return ParsedClause(
            intent="noise",
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.0,
        )

    staff_res = match_staff(clause_norm, staff_list)
    parsed_dt = extract_date(clause_norm, today)
    amount = extract_amount(clause_norm)

    # 1. Undo intent (checked before generic commands)
    if _UNDO_PATTERN.search(clause_norm):
        return ParsedClause(
            intent="undo",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.95,
        )

    # 2. Summary / spoken question intent (e.g. "kitna dena hai?" / "kiti baaki?")
    if (
        _INTERROGATIVE_SUMMARY_RE.search(clause_norm)
        and _SUMMARY_TOPIC_RE.search(clause_norm)
        and not re.search(r"\b(?:diya|diye|dila|dili|li|liya)\b", clause_norm)
    ):
        return ParsedClause(
            intent="summary",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.93,
        )
    if (
        _SUMMARY_PATTERN.search(clause_norm)
        and not _ADVANCE_PATTERN.search(clause_norm)
        and not _HALF_LEAVE_PATTERN.search(clause_norm)
    ):
        return ParsedClause(
            intent="summary",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.92,
        )
    if re.search(
        r"\b(?:who\s+owes|advance\s+kitna|kitna\s+advance|kis\s+par\s+advance|sabka\s+hisaab|hisaab\s+batao?)\b",
        clause_norm,
    ):
        return ParsedClause(
            intent="summary",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.94,
        )

    # 3. Add staff explicit intent
    if _ADD_STAFF_PATTERN.search(clause_norm):
        return ParsedClause(
            intent="add_staff",
            staff_match=staff_res,
            amount=amount,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.90,
        )

    # 4. Entry intents: advance vs half_leave vs full_leave
    has_half = bool(_HALF_LEAVE_PATTERN.search(clause_norm))
    has_full = bool(_FULL_LEAVE_PATTERN.search(clause_norm))
    has_adv = bool(_ADVANCE_PATTERN.search(clause_norm))

    if has_adv and not has_full and not has_half:
        conf = 0.92 if (staff_res.matched or staff_res.ambiguous) and amount is not None else 0.78
        return ParsedClause(
            intent="advance",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            amount=amount,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=conf,
        )

    if has_half:
        conf = 0.92 if (staff_res.matched or staff_res.ambiguous) else 0.80
        return ParsedClause(
            intent="half_leave",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=conf,
        )

    if has_full:
        conf = 0.92 if (staff_res.matched or staff_res.ambiguous) else 0.80
        return ParsedClause(
            intent="full_leave",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=conf,
        )

    # Implicit advance: staff + monetary amount >= 50 without leave words (e.g. "Sunita 1500")
    has_staff = staff_res.matched or staff_res.ambiguous or staff_res.unknown_name
    if has_staff and amount is not None and amount >= 50:
        return ParsedClause(
            intent="advance",
            staff_match=staff_res,
            parsed_date=parsed_dt,
            amount=amount,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.80,
        )

    # 5. Yes / No / Cancel
    yn = detect_yes_no(clause_norm)
    if yn is not None:
        return ParsedClause(
            intent=yn,
            staff_match=staff_res,
            parsed_date=parsed_dt,
            amount=amount,
            normalized_text=clause_norm,
            raw_clause=raw_clause,
            confidence=0.95,
        )

    # 6. Unknown / low confidence (may trigger LLM fallback if configured, or ask_field/noise)
    return ParsedClause(
        intent="unknown",
        staff_match=staff_res,
        parsed_date=parsed_dt,
        amount=amount,
        normalized_text=clause_norm,
        raw_clause=raw_clause,
        confidence=0.25 if (staff_res.matched or amount is not None) else 0.0,
    )


def parse_utterance(raw_text: str, staff_list: list[StaffMember], today: date) -> ParseResult:
    """Parse a spoken or typed utterance into one or more structured clauses."""
    norm = normalize_utterance(raw_text)
    if is_noise(raw_text, norm):
        return ParseResult(
            clauses=[ParsedClause(intent="noise", normalized_text=norm, raw_clause=raw_text, confidence=0.0)],
            normalized_text=norm,
            raw_text=raw_text,
            is_batch=False,
        )

    sub_clauses = split_multi_entries(norm, staff_list)
    parsed_clauses = [_classify_clause(c, raw_text, staff_list, today) for c in sub_clauses]
    return ParseResult(
        clauses=parsed_clauses,
        normalized_text=norm,
        raw_text=raw_text,
        is_batch=len(parsed_clauses) > 1,
    )
