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
    """Deterministic Devanagari -> Roman transliteration with Hindi schwa deletion.

    Hindi drops the inherent 'a' schwa on word-final consonants (and before trailing
    anusvara) in multi-character words (e.g. रमेश -> ramesh, पगार -> pagar).
    """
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
    (r"\bliv\b", "leave"),
    (r"\b(?:ai|e)bs(?:e|a)nt\b", "absent"),
    # English loanwords commonly transcribed in Devanagari
    (r"\b(?:haph|haf)\s+de\b", "half day"),
    (r"\b(?:phul|ful)\s+de\b", "full day"),
    (r"\bk(?:ai|e)ns(?:i|a)l\b", "cancel"),
    (r"\bkan(?:ph|f)a?rm[ae]?\b", "confirm"),
    (r"\bana?du\b", "undo"),
    (r"\bdilit\b", "delete"),
    (r"\bs(?:ai|e)lari\b", "salary"),
    # Half / full day
    (r"\ba?adhe\b|\ba?adha\b|\bardh[ae]?\b|\bardhya\b", "aadha"),
    (r"\bp[ou]+r[ae]\b|\bpurna\b|\bpoorn\b", "poora"),
    (r"\bdi[vw]a?s(?:a)?\b", "din"),
    # Dates & time (Hindi + Marathi)
    (r"\bparaso+n?\b|\bparso+n?\b|\bpara?[vw]a\b", "parso"),
    (r"\budyaa?\b", "tomorrow"),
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
    (r"\bjun\b", "june"),
    (r"\bjulai\b|\bjulaai\b", "july"),
    (r"\bagast\b", "august"),
    (r"\bsita[nm]b[ae]r\b", "september"),
    (r"\baa?ktubar\b|\bactubar\b|\boktubar\b", "october"),
    (r"\bna[vw]a[nm]b[ae]r\b|\bno[vw]a[nm]b[ae]r\b", "november"),
    (r"\bdisa[nm]b[ae]r\b", "december"),
    # Indian number idioms, Devanagari short-vowel spellings & ASR slips
    (r"\bhajaa?r\b|\bhazaa?r\b", "hazaar"),
    (r"\bdedh?\b|\bderh\b|\bdehd\b|\bdead\b(?=\s+(?:sau|so|hazaar|hundred|thousand))", "dedh"),
    (r"\bdha+i\b|\badha+i\b|\bdaa?i\b(?=\s+(?:sau|so|hazaar|hundred|thousand))", "dhai"),
    (
        r"\bsa[vw]a+\b|\bsabaa?\b(?=\s+(?:sau|so|hazaar|ek|do|teen|tin|char|paanch|chhe|saat|aath|nau|\d))",
        "sawa",
    ),
    (
        r"\bsaa?dhe\b|\bsadhe\b|\bsaa?de\b(?=\s+(?:ek|do|teen|tin|char|paanch|chhe|saat|aath|nau|das|\d))",
        "sadhe",
    ),
    (r"\bpau?ne\b|\bpone\b|\bpau?na\b(?=\s+(?:sau|so|hazaar|ek|do|teen|tin|char|paanch|\d))", "paune"),
    (r"\bpa+nch\b|\bpanch\b", "paanch"),
    (r"\bchaa?r\b", "char"),
    (r"\btaa?n\b|\btin\b", "teen"),
    (r"\bchhah\b", "chhe"),
    (r"\bsaa?t\b", "saat"),
    (r"\baa?th\b", "aath"),
    (r"\bunnis\b", "unnees"),
    (r"\bbis\b", "bees"),
    (r"\btis\b", "tees"),
    (r"\bpacha+s\b", "pachas"),
    (r"\bsath\b", "saath"),
    (r"\bpandra+h?\b", "pandrah"),
    (r"\bgyara+h?\b", "gyarah"),
    (r"\bbara+h?\b", "barah"),
    (r"\blaa?kh\b|\blac\b", "lakh"),
    # Currency & common verbs/particles (Hindi + Marathi)
    (r"\brupai?y[ae]?\b|\brupe+s?\b|\brs\.?\b", "rupaye"),
    (r"\bhisaa?b\b", "hisaab"),
    (r"\bbataa?o?\b|\bsaa?ngaa?\b", "batao"),
    (r"\bhataa?o?\b", "hatao"),
    (r"\bnahi+n?\b|\bnahi\b", "nahi"),
    (r"\bhaa?n\b|\bhoy\b", "haan"),
    (r"\bthee?k\b|\bthik\b", "theek"),
    (r"\bsahe?i\b|\bbarobar\b", "sahi"),
    (r"\bradda?\b", "cancel"),
    (r"\bdiyaa?\b|\bdia\b", "diya"),
    (r"\bkoh\b", "ko"),
    (r"\bnet\b(?=\s+(?:kal|aaj|parso|chhutti|aadha|poora))", "ne"),
    (r"\bvetan\b|\bpagaa?r(?:a?ch[aei])?\b|\btankhah\b|\btankhwah\b", "salary"),
    (r"\bba+ki\b|\bshillak\b", "baaki"),
    (r"\bpichh?la\b|\bpichla\b", "last"),
    (r"\baakhiri\b|\bakhiri\b|\bakhri\b", "last"),
    (r"\bvala\b", "wala"),
    (r"\bvali\b", "wali"),
]

_COMPILED_REPLACEMENTS = [(re.compile(pat), repl) for pat, repl in _WORD_REPLACEMENTS]
_SO_SAU_RE = re.compile(
    r"\b(dedh|dhai|sawa|sava|paune|pone|sadhe|ek|do|teen|char|paanch|panch|chhe|saat|aath|nau)\s+so\b"
)
_MAI_AFTER_DAY_RE = re.compile(
    r"(\b(?:(?:3[01]|[12]\d|0?[1-9])(?:st|nd|rd|th)?(?:\s+of)?|tareekh|"
    r"ek|do|teen|char|paanch|chhe|che|saat|aath|nau|das|gyarah|barah|terah|chaudah|pandrah|"
    r"solah|satrah|atharah|unnees|bees|ikkees|baees|teees|chaubees|pachees|pachchis|"
    r"chhabbees|sattaees|atthaees|untees|tees|ikattees|"
    r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|"
    r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty)\s+)maii?\b"
)
_MAI_BEFORE_DAY_RE = re.compile(
    r"\bmaii?(?=\s+(?:(?:3[01]|[12]\d|0?[1-9])(?:st|nd|rd|th)?|tareekh)\b)"
)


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
    # Replace punctuation except hyphens/apostrophes/dots inside numbers/commas for clause splitting
    text = re.sub(r"[?!।\"'()\[\]{}]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    for pattern, replacement in _COMPILED_REPLACEMENTS:
        text = pattern.sub(replacement, text)

    # Normalize "so" -> "sau" after fraction/number replacements (e.g. "सबा दो सो" -> "sawa do sau")
    text = _SO_SAU_RE.sub(r"\1 sau", text)
    # Normalize Hindi "मई" (mai/maii) -> "may" only adjacent to day numbers or "tareekh"
    text = _MAI_AFTER_DAY_RE.sub(r"\1may", text)
    text = _MAI_BEFORE_DAY_RE.sub("may", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text
