from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from ..models import StaffMember
from .dates import MONTH_MAP, WEEKDAY_MAP
from .numbers import ALL_NUMBER_TOKENS

STOPWORDS: set[str] = (
    ALL_NUMBER_TOKENS
    | set(MONTH_MAP)
    | set(WEEKDAY_MAP)
    | {
        "aaj",
        "kal",
        "parso",
        "today",
        "yesterday",
        "tomorrow",
        "tareekh",
        "chhutti",
        "leave",
        "absent",
        "off",
        "aadha",
        "poora",
        "half",
        "full",
        "din",
        "day",
        "days",
        "advance",
        "rupaye",
        "paisa",
        "paise",
        "salary",
        "hisaab",
        "baaki",
        "batao",
        "bata",
        "bataiye",
        "kitna",
        "kitni",
        "kitne",
        "bacha",
        "dena",
        "hai",
        "hain",
        "tha",
        "thi",
        "the",
        "hoga",
        "hogi",
        "lega",
        "legi",
        "lenge",
        "lunga",
        "li",
        "liya",
        "liye",
        "diya",
        "di",
        "diye",
        "gaya",
        "gayi",
        "aaya",
        "aayi",
        "aayega",
        "aayegi",
        "ne",
        "ko",
        "ka",
        "ki",
        "ke",
        "se",
        "mein",
        "me",
        "par",
        "pe",
        "for",
        "to",
        "of",
        "on",
        "in",
        "the",
        "is",
        "was",
        "took",
        "gave",
        "last",
        "wala",
        "wali",
        "hatao",
        "hata",
        "do",
        "undo",
        "delete",
        "cancel",
        "remove",
        "entry",
        "haan",
        "nahi",
        "sahi",
        "theek",
        "galat",
        "yes",
        "no",
        "ok",
        "okay",
        "ji",
        "bhai",
        "bhaiya",
        "didi",
        "aur",
        "and",
        "ya",
        "or",
        "naya",
        "naye",
        "new",
        "staff",
        "jodna",
        "jodo",
        "add",
        "sabka",
        "sab",
        "all",
        "kaun",
        "kis",
        "kiska",
        "who",
        "owes",
        "summary",
        "status",
        "balance",
        "mahine",
        "mahina",
        "month",
        "ab",
        "tak",
        "so",
        "far",
        "ruko",
        "mat",
        "karo",
        "kar",
        "kardo",
        "amount",
        "date",
        "naam",
        "name",
        "rakam",
        "galti",
        "mistake",
        "hello",
        "hi",
        "namaste",
        "boliye",
        "please",
        "plz",
        "chahiye",
        "wapas",
        "lo",
        "le",
        "de",
        "driver",
        "cook",
        "helper",
        "maid",
        "guard",
        "cleaner",
        "ghetli",
        "ghetla",
        "ghenar",
        "dila",
        "dili",
        "dile",
        "denar",
        "hota",
        "hoti",
        "aali",
        "aala",
        "yenar",
        "asnar",
        "la",
        "cha",
        "chi",
        "che",
        "sanga",
        "kadhun",
        "taka",
        "radda",
        "shillak",
        "barobar",
        "hoy",
        "aani",
        "kiti",
    }
)


def phonetic_key(word: str) -> str:
    """Indian-name-friendly phonetic skeleton for fuzzy matching."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return ""
    replacements = [
        ("ph", "f"),
        ("bh", "b"),
        ("dh", "d"),
        ("th", "t"),
        ("kh", "k"),
        ("gh", "g"),
        ("chh", "ch"),
        ("sh", "s"),
        ("ee", "i"),
        ("oo", "u"),
        ("aa", "a"),
        ("w", "v"),
        ("z", "j"),
        ("q", "k"),
        ("y", "i"),
    ]
    for src, dst in replacements:
        w = w.replace(src, dst)
    # Collapse repeated letters (e.g. "sunnita" -> "sunita")
    w = re.sub(r"(.)\1+", r"\1", w)
    return w


def _similarity(token: str, target_name: str) -> float:
    t = token.lower()
    n = target_name.lower()
    if t == n:
        return 1.0
    pt = phonetic_key(t)
    pn = phonetic_key(n)
    if pt and pt == pn:
        return 0.97

    raw_ratio = SequenceMatcher(None, t, n).ratio()
    phon_ratio = SequenceMatcher(None, pt, pn).ratio() if pt and pn else 0.0
    score = 0.5 * raw_ratio + 0.5 * phon_ratio

    # Prefix boost for truncated/misheard names like "suni" -> Sunita & Sunil
    min_len = min(len(t), len(n))
    if min_len >= 4 and (n.startswith(t) or t.startswith(n)):
        score = min(0.92, score + 0.10)
    return score


@dataclass
class StaffMatchResult:
    matched: Optional[StaffMember] = None
    ambiguous: list[StaffMember] = field(default_factory=list)
    unknown_name: Optional[str] = None
    confidence: float = 0.0


def match_staff(normalized_text: str, staff_list: list[StaffMember]) -> StaffMatchResult:
    """Match a staff member by fuzzy/phonetic name, detecting ambiguity or unknown names."""
    tokens = re.findall(r"[a-z]+", normalized_text)
    if not tokens:
        return StaffMatchResult()

    # 1. Exact full-name match first (highest priority, unambiguous)
    for member in staff_list:
        name_low = member.name.lower()
        if re.search(rf"\b{re.escape(name_low)}\b", normalized_text):
            return StaffMatchResult(matched=member, confidence=1.0)

    # 2. Score every non-stopword token (>= 3 chars) against all staff
    candidate_tokens = [t for t in tokens if len(t) >= 3 and t not in STOPWORDS]
    best_by_staff: dict[str, tuple[float, StaffMember]] = {}

    for tok in candidate_tokens:
        for member in staff_list:
            sc = _similarity(tok, member.name)
            prev = best_by_staff.get(member.id)
            if prev is None or sc > prev[0]:
                best_by_staff[member.id] = (sc, member)

    ranked = sorted(best_by_staff.values(), key=lambda x: x[0], reverse=True)
    if ranked:
        top_score, top_member = ranked[0]
        if top_score >= 0.70:
            # Check if runner-up is close enough to be genuinely ambiguous (e.g. "Suni" / "Sunit")
            if len(ranked) >= 2:
                second_score, second_member = ranked[1]
                if second_score >= 0.68 and (top_score - second_score) <= 0.12 and top_score < 0.96:
                    close = [m for sc, m in ranked if top_score - sc <= 0.12 and sc >= 0.68]
                    return StaffMatchResult(ambiguous=close, confidence=top_score)
            return StaffMatchResult(matched=top_member, confidence=top_score)

    # 3. Role fallback (e.g. "driver ne kal chhutti li") if role uniquely identifies one person
    for tok in tokens:
        role_matches = [m for m in staff_list if m.role.lower() == tok]
        if len(role_matches) == 1:
            return StaffMatchResult(matched=role_matches[0], confidence=0.88)

    # 4. Detect a likely unknown person name (token followed by Hindi/Marathi postposition)
    postpos = re.search(r"\b([a-z]{3,})\s+(?:ne|ko|ka|ki|ke|ji|la|cha|chi|che)\b", normalized_text)
    if postpos:
        cand = postpos.group(1)
        if cand not in STOPWORDS:
            return StaffMatchResult(unknown_name=cand.title(), confidence=0.0)

    # Or first remaining non-stopword alphabetic token if clause has a clear action
    if candidate_tokens:
        return StaffMatchResult(unknown_name=candidate_tokens[0].title(), confidence=0.0)

    return StaffMatchResult()
