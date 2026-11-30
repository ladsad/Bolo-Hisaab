from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

MONTH_MAP: dict[str, int] = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

DAY_WORD_MAP: dict[str, int] = {
    "ek": 1,
    "pehli": 1,
    "pehla": 1,
    "one": 1,
    "first": 1,
    "do": 2,
    "doosri": 2,
    "dusri": 2,
    "two": 2,
    "second": 2,
    "teen": 3,
    "teesri": 3,
    "tisri": 3,
    "three": 3,
    "third": 3,
    "char": 4,
    "chauthi": 4,
    "four": 4,
    "fourth": 4,
    "paanch": 5,
    "panch": 5,
    "paanchvi": 5,
    "five": 5,
    "fifth": 5,
    "chhe": 6,
    "che": 6,
    "chhathi": 6,
    "six": 6,
    "sixth": 6,
    "saat": 7,
    "sat": 7,
    "seven": 7,
    "seventh": 7,
    "aath": 8,
    "ath": 8,
    "eight": 8,
    "eighth": 8,
    "nau": 9,
    "nine": 9,
    "ninth": 9,
    "das": 10,
    "ten": 10,
    "tenth": 10,
    "gyarah": 11,
    "eleven": 11,
    "eleventh": 11,
    "barah": 12,
    "twelve": 12,
    "twelfth": 12,
    "terah": 13,
    "tera": 13,
    "thirteen": 13,
    "thirteenth": 13,
    "chaudah": 14,
    "chauda": 14,
    "choudah": 14,
    "fourteen": 14,
    "fourteenth": 14,
    "pandrah": 15,
    "pandra": 15,
    "fifteen": 15,
    "fifteenth": 15,
    "solah": 16,
    "sola": 16,
    "sixteen": 16,
    "sixteenth": 16,
    "satrah": 17,
    "satra": 17,
    "seventeen": 17,
    "seventeenth": 17,
    "atharah": 18,
    "athara": 18,
    "eighteen": 18,
    "eighteenth": 18,
    "unnees": 19,
    "unnis": 19,
    "nineteen": 19,
    "nineteenth": 19,
    "bees": 20,
    "bis": 20,
    "twenty": 20,
    "twentieth": 20,
    "ikkees": 21,
    "ikkis": 21,
    "ekkees": 21,
    "ekkis": 21,
    "baees": 22,
    "bais": 22,
    "baais": 22,
    "teees": 23,
    "teis": 23,
    "teyis": 23,
    "chaubees": 24,
    "chaubis": 24,
    "chobis": 24,
    "pachees": 25,
    "pachchis": 25,
    "pachis": 25,
    "pachhis": 25,
    "chhabbees": 26,
    "chhabbis": 26,
    "chhabis": 26,
    "sattaees": 27,
    "sattais": 27,
    "satais": 27,
    "atthaees": 28,
    "atthais": 28,
    "athais": 28,
    "untees": 29,
    "untis": 29,
    "tees": 30,
    "tis": 30,
    "thirty": 30,
    "thirtieth": 30,
    "ikattees": 31,
    "ikattis": 31,
    "ekattees": 31,
    "ekattis": 31,
}

WEEKDAY_MAP: dict[str, int] = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

FUTURE_CUES = re.compile(
    r"\b(?:"
    r"lega|legi|lenge|lunga|lungi|"
    r"hoga|hogi|honge|"
    r"jayega|jayegi|jaunga|jaungi|"
    r"aayega|aayegi|ayega|ayegi|"
    r"rahega|rahegi|"
    r"dena|denge|dunga|dungi|dega|degi|"
    r"karega|karegi|karunga|karungi|"
    r"chahiye|chahta|chahti|"
    r"aane\s+wala|aane\s+wali|agla|agle|agli|"
    r"ghenar|yeil|yenar|denar|asnar|rahel|"
    r"will|going\s+to|tomorrow|next"
    r")\b"
)

PAST_CUES = re.compile(
    r"\b(?:"
    r"li|liya|liye|tha|thi|the|"
    r"gaya|gayi|gaye|"
    r"aaya|aayi|aaye|aya|ayi|"
    r"diya|di|diye|"
    r"kiya|ki\s+thi|ki\s+chhutti|"
    r"nahi\s+aaya|nahi\s+aayi|"
    r"ghetli|ghetla|dila|dili|dile|hota|hoti|aali|aala|"
    r"took|gave|was|had|yesterday|pichle|last"
    r")\b"
)


@dataclass
class ParsedDate:
    resolved: date
    inferred_today: bool
    tense: str  # "past" | "future" | "present"
    explicit_label: str


def detect_tense(normalized_text: str) -> str:
    """Detect whether the clause refers to future or past (defaults to past for logging)."""
    has_future = bool(FUTURE_CUES.search(normalized_text))
    has_past = bool(PAST_CUES.search(normalized_text))
    if has_future and not has_past:
        return "future"
    if has_future and has_past:
        # Check which cue appears later / is the main verb (e.g. "kal chhutti lega" -> future)
        last_f = list(FUTURE_CUES.finditer(normalized_text))[-1].start()
        last_p = list(PAST_CUES.finditer(normalized_text))[-1].start()
        return "future" if last_f > last_p else "past"
    return "past"


_MONTH_PAT = "|".join(sorted(MONTH_MAP.keys(), key=len, reverse=True))
_DAY_WORD_PAT = "|".join(sorted(DAY_WORD_MAP.keys(), key=len, reverse=True))

_DM_DIGIT_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?:\s+of)?\s+({_MONTH_PAT})(?:,?\s+(20[1-3]\d))?\b"
)
_MD_DIGIT_RE = re.compile(
    rf"\b({_MONTH_PAT})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(20[1-3]\d))?\b"
)
_DM_WORD_RE = re.compile(
    rf"\b({_DAY_WORD_PAT})(?:\s+of)?\s+({_MONTH_PAT})(?:,?\s+(20[1-3]\d))?\b"
)
_MD_WORD_RE = re.compile(
    rf"\b({_MONTH_PAT})\s+({_DAY_WORD_PAT})"
    r"(?!\s+(?:sau|hazaar|hundred|thousand|lakh|k|rupaye|advance)\b)"
    r"(?:,?\s+(20[1-3]\d))?\b"
)
_NUMERIC_DM_RE = re.compile(
    r"(?<![\d/-])(\d{1,2})([/-])(\d{1,2})(?:\2(\d{2}|\d{4}))?(?![\d/-])"
)
_TAREEKH_DIGIT_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+tareekh\b")
_TAREEKH_WORD_RE = re.compile(rf"\b({_DAY_WORD_PAT})\s+tareekh\b")
_BARE_ORDINAL_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b(?!\s+half\b)")
_KO_DIGIT_RE = re.compile(r"(?<![\d./-])(\d{1,2})\s+ko\b")
_KO_WORD_RE = re.compile(rf"\b({_DAY_WORD_PAT})\s+ko\b")


def _safe_date(year: int, month: int, day: int) -> date | None:
    if not (1 <= month <= 12):
        return None
    max_day = calendar.monthrange(year, month)[1]
    if 1 <= day <= max_day:
        return date(year, month, day)
    return None


def extract_date(normalized_text: str, today: date) -> ParsedDate:
    """Resolve relative Hindi/English dates, weekdays, and explicit calendar dates."""
    tense = detect_tense(normalized_text)

    # 1. ISO date YYYY-MM-DD
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", normalized_text)
    if iso:
        d = _safe_date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 2. Explicit day + month / month + day (ordinals, "of", optional year, or day-word)
    dm = _DM_DIGIT_RE.search(normalized_text)
    if dm:
        yr = int(dm.group(3)) if dm.group(3) else today.year
        d = _safe_date(yr, MONTH_MAP[dm.group(2)], int(dm.group(1)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    md = _MD_DIGIT_RE.search(normalized_text)
    if md:
        yr = int(md.group(3)) if md.group(3) else today.year
        d = _safe_date(yr, MONTH_MAP[md.group(1)], int(md.group(2)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    dm_word = _DM_WORD_RE.search(normalized_text)
    if dm_word:
        yr = int(dm_word.group(3)) if dm_word.group(3) else today.year
        d = _safe_date(yr, MONTH_MAP[dm_word.group(2)], DAY_WORD_MAP[dm_word.group(1)])
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    md_word = _MD_WORD_RE.search(normalized_text)
    if md_word:
        yr = int(md_word.group(3)) if md_word.group(3) else today.year
        d = _safe_date(yr, MONTH_MAP[md_word.group(1)], DAY_WORD_MAP[md_word.group(2)])
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 3. Indian numeric dates DD/MM, DD/MM/YYYY, DD/MM/YY, DD-MM, DD-MM-YYYY, DD-MM-YY
    for num_m in _NUMERIC_DM_RE.finditer(normalized_text):
        day = int(num_m.group(1))
        month = int(num_m.group(3))
        if not (1 <= day <= 31 and 1 <= month <= 12):
            continue
        yr_raw = num_m.group(4)
        if yr_raw is None:
            year = today.year
        elif len(yr_raw) == 2:
            year = 2000 + int(yr_raw)
        else:
            year = int(yr_raw)
            if not (1900 <= year <= 2100):
                continue
        d = _safe_date(year, month, day)
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 4. "<day> tareekh" or "<word-number> tareekh" -> current month
    tar = _TAREEKH_DIGIT_RE.search(normalized_text)
    if tar:
        d = _safe_date(today.year, today.month, int(tar.group(1)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    tar_word = _TAREEKH_WORD_RE.search(normalized_text)
    if tar_word:
        d = _safe_date(today.year, today.month, DAY_WORD_MAP[tar_word.group(1)])
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 5. Explicit English relative words
    if re.search(r"\bday\s+before\s+yesterday\b", normalized_text):
        d = today - timedelta(days=2)
        return ParsedDate(d, False, "past", f"parso ({d.strftime('%d %b')})")
    if re.search(r"\bday\s+after\s+tomorrow\b", normalized_text):
        d = today + timedelta(days=2)
        return ParsedDate(d, False, "future", f"parso ({d.strftime('%d %b')})")
    if re.search(r"\byesterday\b", normalized_text):
        d = today - timedelta(days=1)
        return ParsedDate(d, False, "past", f"kal ({d.strftime('%d %b')})")
    if re.search(r"\btomorrow\b", normalized_text):
        d = today + timedelta(days=1)
        return ParsedDate(d, False, "future", f"kal ({d.strftime('%d %b')})")
    if re.search(r"\b(?:aaj|today)\b", normalized_text):
        return ParsedDate(today, False, "present", f"aaj ({today.strftime('%d %b')})")

    # 6. Hindi tense-dependent "parso" and "kal"
    if re.search(r"\bparso\b", normalized_text):
        delta = 2 if tense == "future" else -2
        d = today + timedelta(days=delta)
        return ParsedDate(d, False, tense, f"parso ({d.strftime('%d %b')})")

    if re.search(r"\bkal\b", normalized_text):
        delta = 1 if tense == "future" else -1
        d = today + timedelta(days=delta)
        return ParsedDate(d, False, tense, f"kal ({d.strftime('%d %b')})")

    # 7. Weekday names (Monday..Sunday, already normalized from Hindi somvar..ravivar)
    weekday_pat = "|".join(WEEKDAY_MAP.keys())
    wm = re.search(rf"\b({weekday_pat})\b", normalized_text)
    if wm:
        target_wd = WEEKDAY_MAP[wm.group(1)]
        cur_wd = today.weekday()
        if tense == "future":
            diff = (target_wd - cur_wd) % 7
            if diff == 0:
                diff = 7
            d = today + timedelta(days=diff)
        else:
            diff = (cur_wd - target_wd) % 7
            if diff == 0:
                diff = 7
            d = today - timedelta(days=diff)
        return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 8. Bare ordinal dates ("on 25th", "on the 14th", "22nd") -> current month
    for ord_m in _BARE_ORDINAL_RE.finditer(normalized_text):
        d = _safe_date(today.year, today.month, int(ord_m.group(1)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 9. Hindi "<1..31> ko" or "<word-number 1..31> ko" -> current month
    for ko_m in _KO_DIGIT_RE.finditer(normalized_text):
        day = int(ko_m.group(1))
        if 1 <= day <= 31:
            d = _safe_date(today.year, today.month, day)
            if d:
                return ParsedDate(d, False, tense, d.strftime("%d %b"))

    for ko_w in _KO_WORD_RE.finditer(normalized_text):
        d = _safe_date(today.year, today.month, DAY_WORD_MAP[ko_w.group(1)])
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 10. Default to today (explicitly marked as inferred so read-back states "aaj")
    return ParsedDate(today, True, "present", f"aaj ({today.strftime('%d %b')})")


_MONTH_NAMES = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def format_date_hi(entry_date: date, today: date) -> str:
    """Format a date naturally for Hinglish confirmation read-back."""
    base = f"{entry_date.day} {_MONTH_NAMES[entry_date.month]}"
    diff = (entry_date - today).days
    if diff == 0:
        return f"aaj {base}"
    if diff == -1:
        return f"kal {base}"
    if diff == 1:
        return f"kal (aane wala) {base}"
    if diff == -2:
        return f"parso {base}"
    if diff == 2:
        return f"parso (aane wala) {base}"
    return base


def format_date_en(entry_date: date, today: date) -> str:
    """Format a date naturally for English confirmation read-back."""
    base = f"{entry_date.day} {_MONTH_NAMES[entry_date.month]}"
    diff = (entry_date - today).days
    if diff == 0:
        return f"today {base}"
    if diff == -1:
        return f"yesterday {base}"
    if diff == 1:
        return f"tomorrow {base}"
    if diff == -2:
        return f"day before yesterday {base}"
    if diff == 2:
        return f"day after tomorrow {base}"
    return base
