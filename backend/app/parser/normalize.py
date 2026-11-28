from __future__ import annotations

import re
import unicodedata

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

INDEPENDENT_VOWELS: dict[str, str] = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "i",
    "उ": "u",
    "ऊ": "u",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऑ": "o",
    "ऍ": "e",
}

MATRAS: dict[str, str] = {
    "ा": "a",
    "ि": "i",
    "ी": "i",
    "ु": "u",
    "ू": "u",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ॉ": "o",
    "ॅ": "e",
}

CONSONANTS: dict[str, str] = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "n",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "n",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "ळ": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
}

NUKTA_CONSONANTS: dict[str, str] = {
    "क": "q",
    "ख": "kh",
    "ग": "g",
    "ज": "z",
    "ड": "d",
    "ढ": "dh",
    "फ": "f",
    "य": "y",
}

HALANT = "्"
NUKTA = "़"
ANUSVARA = "ं"
CHANDRABINDU = "ँ"
VISARGA = "ः"


def _is_devanagari(ch: str) -> bool:
    return "\u0900" <= ch <= "\u097f"


def transliterate_devanagari_word(word: str) -> str:
    """Deterministic Devanagari -> Roman transliteration with Hindi schwa deletion."""
    out: list[str] = []
    n = len(word)
    i = 0
    while i < n:
        ch = word[i]
        if ch in INDEPENDENT_VOWELS:
            out.append(INDEPENDENT_VOWELS[ch])
            i += 1
            continue

        if ch in CONSONANTS:
            if i + 1 < n and word[i + 1] == NUKTA:
                base = NUKTA_CONSONANTS.get(ch, CONSONANTS[ch])
                i += 2
            else:
                base = CONSONANTS[ch]
                i += 1

            if i < n and word[i] == HALANT:
                out.append(base)
                i += 1
            elif i < n and word[i] in MATRAS:
                out.append(base + MATRAS[word[i]])
                i += 1
            else:
                # Drop inherent schwa at end of multi-character words (e.g. रमेश -> ramesh)
                # or right before a trailing anusvara on a non-first consonant
                is_word_end = i == n or (i == n - 1 and word[i] in (ANUSVARA, CHANDRABINDU))
                if is_word_end and len(out) > 0:
                    out.append(base)
                else:
                    out.append(base + "a")
            continue

        if ch in (ANUSVARA, CHANDRABINDU):
            out.append("n")
            i += 1
        elif ch == VISARGA:
            out.append("h")
            i += 1
        elif ch == "।":
            out.append(".")
            i += 1
        elif ch == NUKTA or ch == HALANT:
            i += 1
        else:
            out.append(ch)
            i += 1

    return "".join(out)


def transliterate_devanagari(text: str) -> str:
    """Convert any Devanagari tokens in text to Roman script while preserving Latin text."""
    text = text.translate(DEVANAGARI_DIGITS)
    if not any(_is_devanagari(c) for c in text):
        return text

    parts = re.split(r"([\u0900-\u097f]+)", text)
    converted: list[str] = []
    for part in parts:
        if part and any(_is_devanagari(c) for c in part):
            converted.append(transliterate_devanagari_word(part))
        else:
            converted.append(part)
    return "".join(converted)


# Post-transliteration & Hinglish ASR normalization rules (ordered carefully)
_WORD_REPLACEMENTS: list[tuple[str, str]] = [
    # Advance variants (Devanagari transliterations + Hinglish ASR typos)
    (r"\b(?:ai|ae|a|e)da?[vw]a+n[sc]e?\b", "advance"),
    (r"\bedavans\b|\badavans\b|\bedvans\b|\badvans\b|\bavdans\b", "advance"),
    (r"\budhaar\b|\budhar\b|\bpeshgi\b", "advance"),
    # Leave variants (Hindi + Marathi + common ASR slips)
    (r"\bch+h?o?u+t+h?i+y?a?n?\b", "chhutti"),
    (r"\bsut+i+\b|\bsut+ya\b", "chhutti"),
    (r"\bchh?ot+i\b", "chhutti"),
    # Half / full day
    (r"\ba?adhe\b|\ba?adha\b|\bardh[ae]?\b|\bardhya\b", "aadha"),
    (r"\bp[ou]+r[ae]\b|\bpurna\b|\bpoorn\b", "poora"),
    # Dates & time
    (r"\bparaso+n?\b|\bparso+n?\b", "parso"),
    (r"\bkaal\b|\bkal\b", "kal"),
    (r"\baaj\b|\baj\b", "aaj"),
    (r"\btareekh\b|\btarikh\b|\btarik\b", "tareekh"),
    # Hindi/Marathi weekdays
    (r"\bsoma?[vw]aa?r\b", "monday"),
    (r"\bmangala?[vw]aa?r\b", "tuesday"),
    (r"\bbudha?[vw]aa?r\b", "wednesday"),
    (r"\bguru[vw]aa?r\b|\bveera?[vw]aa?r\b|\bvir[vw]aa?r\b", "thursday"),
    (r"\bshukra[vw]aa?r\b", "friday"),
    (r"\bshani[vw]aa?r\b", "saturday"),
    (r"\bravi[vw]aa?r\b|\bit[vw]aa?r\b", "sunday"),
    # Hindi month transliterations
    (r"\bjanava?ri\b|\bjanwari\b", "january"),
    (r"\bfarava?ri\b|\bfarwari\b|\bpharavari\b", "february"),
    (r"\baprail\b", "april"),
    (r"\bjulai\b|\bjulaai\b", "july"),
    (r"\bagast\b", "august"),
    (r"\bsitambar\b|\bsitamber\b", "september"),
    (r"\baktubar\b|\bactubar\b|\boktubar\b", "october"),
    (r"\bna[vw]ambar\b|\bna[vw]amber\b|\bnovambar\b", "november"),
    (r"\bdisambar\b|\bdisamber\b", "december"),
    # Indian number idioms & multipliers
    (r"\bhajaa?r\b|\bhazaa?r\b", "hazaar"),
    (r"\bdedh\b|\bderh\b|\bdehd\b|\bdead\b(?=\s+(?:sau|so|hazaar|hundred|thousand))", "dedh"),
    (r"\bdha+i\b|\badha+i\b", "dhai"),
    (r"\bsa[vw]a+\b", "sawa"),
    (r"\bsaa?dhe\b|\bsadhe\b", "sadhe"),
    (r"\bpau?ne\b|\bpone\b", "paune"),
    (r"\bpa+nch\b|\bpanch\b", "paanch"),
    (r"\bchaa?r\b", "char"),
    (r"\btaa?n\b", "teen"),
    (r"\bsaa?t\b", "saat"),
    (r"\baa?th\b", "aath"),
    (r"\bpacha+s\b", "pachas"),
    (r"\bpandra+h?\b", "pandrah"),
    (r"\bgyara+h?\b", "gyarah"),
    (r"\bbara+h?\b", "barah"),
    (r"\blaa?kh\b|\blac\b", "lakh"),
    # Currency & common verbs/particles
    (r"\brupai?y[ae]?\b|\brupe+s?\b|\brs\.?\b", "rupaye"),
    (r"\bhisaa?b\b", "hisaab"),
    (r"\bbataa?o?\b", "batao"),
    (r"\bhataa?o?\b", "hatao"),
    (r"\bnahi+n?\b|\bnahi\b", "nahi"),
    (r"\bhaa?n\b", "haan"),
    (r"\bthee?k\b|\bthik\b", "theek"),
    (r"\bsahe?i\b", "sahi"),
    (r"\bdiyaa?\b|\bdia\b", "diya"),
    (r"\bkoh\b", "ko"),
    (r"\bnet\b(?=\s+(?:kal|aaj|parso|chhutti|aadha|poora))", "ne"),
    (r"\bvetan\b|\bpagar\b|\btankhah\b|\btankhwah\b", "salary"),
    (r"\bba+ki\b", "baaki"),
    (r"\bpichh?la\b|\bpichla\b", "last"),
    (r"\baakhiri\b|\bakhiri\b|\bakhri\b", "last"),
    (r"\bvala\b", "wala"),
    (r"\bvali\b", "wali"),
]

_COMPILED_REPLACEMENTS = [(re.compile(pat), repl) for pat, repl in _WORD_REPLACEMENTS]


def normalize_utterance(raw_text: str) -> str:
    """Normalize Devanagari/Hinglish/English/Marathi utterance to clean lowercase Roman text."""
    if not raw_text:
        return ""
    text = unicodedata.normalize("NFKC", raw_text)
    text = transliterate_devanagari(text)
    text = text.replace("₹", " rupaye ")
    text = text.lower()
    # Keep commas inside numbers (2,500) before removing stray punctuation
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    # Normalize "so" -> "sau" ONLY when preceded by Indian fraction/number words
    text = re.sub(
        r"\b(dedh|dhai|sawa|sava|paune|pone|sadhe|ek|do|teen|char|paanch|panch|chhe|saat|aath|nau)\s+so\b",
        r"\1 sau",
        text,
    )
    # Replace punctuation except hyphens/apostrophes/dots inside numbers/commas for clause splitting
    text = re.sub(r"[?!।\"'()\[\]{}]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    for pattern, replacement in _COMPILED_REPLACEMENTS:
        text = pattern.sub(replacement, text)

    text = re.sub(r"\s+", " ", text).strip()
    return text
