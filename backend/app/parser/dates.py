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


def _safe_date(year: int, month: int, day: int) -> date | None:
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

    # 2. Explicit day + month ("14 november", "14 nov") or month + day ("november 14")
    month_names = "|".join(MONTH_MAP.keys())
    dm = re.search(rf"\b(\d{{1,2}})\s+({month_names})\b", normalized_text)
    if dm:
        d = _safe_date(today.year, MONTH_MAP[dm.group(2)], int(dm.group(1)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    md = re.search(rf"\b({month_names})\s+(\d{{1,2}})\b", normalized_text)
    if md:
        d = _safe_date(today.year, MONTH_MAP[md.group(1)], int(md.group(2)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 3. "14 tareekh" -> 14th of current month
    tar = re.search(r"\b(\d{1,2})\s+tareekh\b", normalized_text)
    if tar:
        d = _safe_date(today.year, today.month, int(tar.group(1)))
        if d:
            return ParsedDate(d, False, tense, d.strftime("%d %b"))

    # 4. Explicit English relative words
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

    # 5. Hindi tense-dependent "parso" and "kal"
    if re.search(r"\bparso\b", normalized_text):
        delta = 2 if tense == "future" else -2
        d = today + timedelta(days=delta)
        return ParsedDate(d, False, tense, f"parso ({d.strftime('%d %b')})")

    if re.search(r"\bkal\b", normalized_text):
        delta = 1 if tense == "future" else -1
        d = today + timedelta(days=delta)
        return ParsedDate(d, False, tense, f"kal ({d.strftime('%d %b')})")

    # 6. Weekday names (Monday..Sunday, already normalized from Hindi somvar..ravivar)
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

    # 7. Default to today (explicitly marked as inferred so read-back states "aaj")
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
