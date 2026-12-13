# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re
import unicodedata

# EPC rules: only latin letters A-Z, a-z, digits 0-9, spaces and a limited
# set of punctuation are allowed in SEPA structured data.  Everything else
# must be transliterated or stripped.

# Ligatures and special letters transliterated to ascii combinations.
EPC_TRANSLITERATION_MAP = {
    "ß": "ss",  # German eszett
    "Ä": "Ae",
    "ä": "ae",
    "Ö": "Oe",
    "ö": "oe",
    "Ü": "Ue",
    "ü": "ue",
    "Å": "Aa",
    "å": "aa",
    # Nordic
    "Æ": "Ae",
    "æ": "ae",
    "Ø": "Oe",
    "ø": "oe",
    # Polish
    "Ł": "L",
    "ł": "l",
    "Ą": "A",
    "ą": "a",
    "Ć": "C",
    "ć": "c",
    "Ę": "E",
    "ę": "e",
    "Ń": "N",
    "ń": "n",
    "Ó": "O",
    "ó": "o",
    "Ś": "S",
    "ś": "s",
    "Ź": "Z",
    "ź": "z",
    "Ż": "Z",
    "ż": "z",
    "Ž": "Z",
    "ž": "z",
    # Turkish
    "Ğ": "G",
    "ğ": "g",
    "İ": "I",
    "ı": "i",
    "Ş": "S",
    "ş": "s",
    # Greek
    "Α": "A",
    "Β": "B",
    "Γ": "G",
    "Δ": "D",
    "Ε": "E",
    "Ζ": "Z",
    "Η": "E",
    "Θ": "TH",
    "Ι": "I",
    "Κ": "K",
    "Λ": "L",
    "Μ": "M",
    "Ν": "N",
    "Ο": "O",
    "Π": "P",
    "Ρ": "R",
    "Σ": "S",
    "Τ": "T",
    "Υ": "Y",
    "Φ": "PH",
    "Χ": "CH",
    "Ψ": "PS",
    "Ω": "O",
    "α": "a",
    "β": "b",
    "γ": "g",
    "δ": "d",
    "ε": "e",
    "ζ": "z",
    "η": "e",
    "θ": "th",
    "ι": "i",
    "κ": "k",
    "λ": "l",
    "μ": "m",
    "ν": "n",
    "ξ": "x",
    "ο": "o",
    "π": "p",
    "ρ": "r",
    "ς": "s",
    "σ": "s",
    "τ": "t",
    "υ": "y",
    "φ": "ph",
    "χ": "ch",
    "ψ": "ps",
    "ω": "w",
    # Cyrillic
    "А": "A",
    "Б": "B",
    "В": "V",
    "Г": "G",
    "Д": "D",
    "Е": "E",
    "Ж": "Zh",
    "З": "Z",
    "И": "I",
    "Й": "I",
    "К": "K",
    "Л": "L",
    "М": "M",
    "Н": "N",
    "О": "O",
    "П": "P",
    "Р": "R",
    "С": "S",
    "Т": "T",
    "У": "U",
    "Ф": "F",
    "Х": "Kh",
    "Ц": "Tc",
    "Ч": "Ch",
    "Ш": "Sh",
    "Щ": "Shch",
    "Ъ": "Ie",
    "Ы": "Y",
    "Ь": "I",
    "Э": "E",
    "Ю": "Iu",
    "Я": " Ia",
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "i",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "tc",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "ie",
    "ы": "y",
    "ь": "i",
    "э": "e",
    "ю": "iu",
    "я": "ia",
}

# Characters allowed in EPC names (Latin-1 range plus a few extras).
EPC_ALLOWED_RE = re.compile(
    "[^A-Za-z0-9 .,:()/-]"
)


def epc_transliterate(text):
    """Transliterate non-latin characters to their EPC latin equivalent."""
    if not text:
        return text
    for char, repl in EPC_TRANSLITERATION_MAP.items():
        if char in text:
            text = text.replace(char, repl)
    return text


def epc_sanitize_text(text, max_length=None):
    """Sanitize a free text field to the EPC allowed latin character set.

    - Unicode NFKD decomposition removes accents.
    - Ligatures and special letters are transliterated.
    - Remaining disallowed characters are stripped.
    """
    if not text:
        return ""
    # Special transliteration first (before accent folding destroys info).
    text = epc_transliterate(text)
    # NFKD decomposition then remove combining marks (accents).
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    # Strip disallowed characters.
    text = EPC_ALLOWED_RE.sub("", text)
    # Collapse whitespace.
    text = re.sub(" +", " ", text).strip()
    if max_length:
        text = text[:max_length]
    return text


def normalize_iban(iban):
    """Remove all non-alphanumeric characters and upper-case an IBAN."""
    if not iban:
        return ""
    return re.sub("[^A-Za-z0-9]", "", iban).upper()


def clean_bic(bic):
    """Clean a BIC: strip whitespace/slashes, upper-case, keep 8 or 11 chars."""
    if not bic:
        return ""
    bic = re.sub("[^A-Za-z0-9]", "", bic).upper()
    if bic.endswith("XXX") and len(bic) == 11:
        return bic[:8]
    return bic


def is_swiss_qr_iban(iban):
    """Return True when the IBAN is a Swiss (or Liechtenstein) QR-IBAN.

    QR-IBANs are CH/LI IBANs whose IBAN identifier digits (positions 4:9)
    fall in the range 30000..31999.
    """
    if not iban:
        return False
    iban = normalize_iban(iban)
    if not (iban.startswith("CH") or iban.startswith("LI")):
        return False
    iid = iban[4:9]
    if not iid.isdigit():
        return False
    return 30000 <= int(iid) <= 31999