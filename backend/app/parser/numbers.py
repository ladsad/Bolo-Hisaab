from __future__ import annotations

import re
from typing import Optional

from .dates import DAY_WORD_MAP, MONTH_MAP

UNIT_WORDS: dict[str, int] = {
    # Hindi
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "paanch": 5,
    "chhe": 6,
    "che": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "gyarah": 11,
    "barah": 12,
    "terah": 13,
    "chaudah": 14,
    "pandrah": 15,
    "solah": 16,
    "satrah": 17,
    "atharah": 18,
    "unnees": 19,
    "bees": 20,
    "pachees": 25,
    "pachchis": 25,
    "tees": 30,
    "paintees": 35,
    "chalis": 40,
    "paintalis": 45,
    "pachas": 50,
    "saath": 60,
    "sattar": 70,
    "pichattar": 75,
    "assi": 80,
    "nabbe": 90,
    # English
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

MULTIPLIERS: dict[str, int] = {
    "sau": 100,
    "hundred": 100,
    "hazaar": 1000,
    "thousand": 1000,
    "k": 1000,
    "lakh": 100000,
}

FRACTION_PREFIXES: dict[str, float] = {
    "dedh": 1.5,
    "dhai": 2.5,
}

MODIFIER_OFFSETS: dict[str, float] = {
    "sawa": 0.25,
    "sadhe": 0.5,
    "paune": -0.25,
}

ALL_NUMBER_TOKENS = (
    set(UNIT_WORDS)
    | set(MULTIPLIERS)
    | set(FRACTION_PREFIXES)
    | set(MODIFIER_OFFSETS)
)

# Strip date & leave-day count numbers before extracting money amounts
_LEAVE_COUNT_PATTERN = re.compile(
    r"\b(?:\d+(?:\.\d+)?|ek|do|teen|char|paanch|aadha|poora|one|two|three|four|five|half|full)\s+(?:din|days?|day)\b"
)
_MONTH_PAT = "|".join(sorted(MONTH_MAP.keys(), key=len, reverse=True))
_DAY_WORD_PAT = "|".join(sorted(DAY_WORD_MAP.keys(), key=len, reverse=True))
_DAY_NUM = r"(?:3[01]|[12]\d|0?[1-9])"
_MONTH_NUM = r"(?:1[0-2]|0?[1-9])"
_EXPLICIT_DATE_PATTERN = re.compile(
    rf"(?:"
    rf"\b\d{{4}}-\d{{2}}-\d{{2}}\b|"
    rf"(?<![\d/-]){_DAY_NUM}/{_MONTH_NUM}(?:/(?:\d{{4}}|\d{{2}}))?(?![\d/-])|"
    rf"(?<![\d/-]){_DAY_NUM}-{_MONTH_NUM}(?:-(?:\d{{4}}|\d{{2}}))?(?![\d/-])|"
    rf"\b{_DAY_NUM}(?:st|nd|rd|th)?(?:\s+of)?\s+(?:{_MONTH_PAT})(?:,?\s+20[1-3]\d)?\b|"
    rf"\b(?:{_DAY_WORD_PAT})(?:\s+of)?\s+(?:{_MONTH_PAT})(?:,?\s+20[1-3]\d)?\b|"
    rf"\b(?:{_MONTH_PAT})\s+{_DAY_NUM}(?:st|nd|rd|th)?(?:,?\s+20[1-3]\d)?\b|"
    rf"\b(?:{_MONTH_PAT})\s+(?:{_DAY_WORD_PAT})"
    r"(?!\s+(?:sau|hazaar|hundred|thousand|lakh|k|rupaye|advance)\b)"
    rf"(?:,?\s+20[1-3]\d)?\b|"
    rf"\b{_DAY_NUM}(?:st|nd|rd|th)?\s+tareekh\b|"
    rf"\b(?:{_DAY_WORD_PAT})\s+tareekh\b|"
    rf"\b{_DAY_NUM}(?:st|nd|rd|th)\b(?!\s+half\b)|"
    rf"(?<![\d./-]){_DAY_NUM}\s+ko\b|"
    rf"\b(?:{_DAY_WORD_PAT})\s+ko\b"
    rf")"
)


def _parse_word_sequence(tokens: list[str]) -> Optional[int]:
    """Parse a contiguous run of Indian/English number words into an integer.

    Supports Indian fractional idioms: dedh=1.5x, dhai=2.5x, sawa=+0.25,
    sadhe=+0.5, paune=-0.25 (e.g. paune teen sau = 2.75 * 100 = 275).
    """
    if not tokens:
        return None

    total = 0.0
    current = 0.0
    i = 0
    n = len(tokens)
    consumed_any = False

    while i < n:
        tok = tokens[i]

        # dedh / dhai (1.5 / 2.5)
        if tok in FRACTION_PREFIXES:
            val = FRACTION_PREFIXES[tok]
            if i + 1 < n and tokens[i + 1] in MULTIPLIERS:
                total += val * MULTIPLIERS[tokens[i + 1]]
                i += 2
            else:
                # e.g. bare "dedh" without multiplier rarely stands as currency; skip unless alone
                current += val
                i += 1
            consumed_any = True
            continue

        # sawa (+0.25), sadhe (+0.5), paune (-0.25)
        if tok in MODIFIER_OFFSETS:
            offset = MODIFIER_OFFSETS[tok]
            if i + 1 < n and tokens[i + 1] in MULTIPLIERS:
                # sawa sau = 1.25 * 100 = 125; paune sau = 0.75 * 100 = 75
                base = 1.0 + offset
                total += base * MULTIPLIERS[tokens[i + 1]]
                i += 2
                consumed_any = True
                continue
            if i + 1 < n and (tokens[i + 1] in UNIT_WORDS or tokens[i + 1].isdigit()):
                nxt = tokens[i + 1]
                num = float(UNIT_WORDS[nxt]) if nxt in UNIT_WORDS else float(nxt)
                if i + 2 < n and tokens[i + 2] in MULTIPLIERS:
                    # sawa do sau = 2.25 * 100 = 225; paune teen sau = 2.75 * 100 = 275
                    total += (num + offset) * MULTIPLIERS[tokens[i + 2]]
                    i += 3
                    consumed_any = True
                    continue
                current += num + offset
                i += 2
                consumed_any = True
                continue
            i += 1
            continue

        # Plain digit token followed by multiplier (e.g., "2 hazaar", "5 sau")
        if re.fullmatch(r"\d+(?:\.\d+)?", tok):
            num = float(tok)
            if i + 1 < n and tokens[i + 1] in MULTIPLIERS:
                total += num * MULTIPLIERS[tokens[i + 1]]
                i += 2
            else:
                current += num
                i += 1
            consumed_any = True
            continue

        if tok in UNIT_WORDS:
            current += UNIT_WORDS[tok]
            consumed_any = True
            i += 1
            continue

        if tok in MULTIPLIERS:
            mult = MULTIPLIERS[tok]
            if current == 0.0:
                # Bare "hazaar" or "sau" (e.g. "Sunita ko hazaar advance diya") -> 1000 / 100
                total += float(mult)
            else:
                total += current * mult
                current = 0.0
            consumed_any = True
            i += 1
            continue

        i += 1

    result = total + current
    if not consumed_any or result <= 0:
        return None
    return int(round(result))


def extract_amount(normalized_text: str) -> Optional[int]:
    """Extract a monetary amount from normalized Hindi/Hinglish/English text."""
    if not normalized_text:
        return None

    cleaned = _EXPLICIT_DATE_PATTERN.sub(" ", normalized_text)
    cleaned = _LEAVE_COUNT_PATTERN.sub(" ", cleaned)

    # Check shorthand like "2.5k" or "2k" first
    k_match = re.search(r"\b(\d+(?:\.\d+)?)\s*k\b", cleaned)
    if k_match:
        return int(round(float(k_match.group(1)) * 1000))

    # Extract maximal contiguous number-word/digit runs
    raw_tokens = re.findall(r"[a-z]+|\d+(?:\.\d+)?", cleaned)
    runs: list[list[str]] = []
    cur_run: list[str] = []

    for tok in raw_tokens:
        is_num_tok = tok in ALL_NUMBER_TOKENS or bool(re.fullmatch(r"\d+(?:\.\d+)?", tok))
        if is_num_tok:
            cur_run.append(tok)
        elif tok in ("and", "aur") and cur_run:
            # Allow connector inside compound spoken numbers ("two thousand and five hundred")
            continue
        else:
            if cur_run:
                runs.append(cur_run)
                cur_run = []
    if cur_run:
        runs.append(cur_run)

    # Prefer runs with multipliers or digits > 10 over tiny stray numbers
    best_val: Optional[int] = None
    best_score = -1
    for run in runs:
        # Ignore bare single "ek" / "one" / "do" when no multiplier or currency exists
        if len(run) == 1 and run[0] in ("ek", "one", "do", "two") and "rupaye" not in cleaned:
            continue
        val = _parse_word_sequence(run)
        if val is None:
            continue
        has_mult = any(t in MULTIPLIERS or t in FRACTION_PREFIXES or t in MODIFIER_OFFSETS for t in run)
        score = (2 if has_mult else 1) + (1 if val >= 50 else 0)
        if score > best_score or (score == best_score and (best_val is None or val > best_val)):
            best_score = score
            best_val = val

    return best_val
