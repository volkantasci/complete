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


BBA_RE = re.compile(r"^\++(\d{3})/(\d{4})/(\d{5})\++$")
ISO_11649_RE = re.compile(r"^RF\d{2}[A-Z0-9]{1,21}$")
BIC_RE = re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")
US_DISALLOWED_RE = re.compile(r"[*+:'~]")
# Unstructured remittance text: latin letters, digits, spaces and the EPC
# punctuation plus the '+' produced from an '&' and the '/' separators.
EPC_USTRD_RE = re.compile(r"[^A-Za-z0-9 .,:()/+&-]")

NORDIC_COUNTRIES = ("DK", "FI", "NO", "SE")


def mod_97(value: str) -> int:
    """Return the ISO 7064 MOD 97-10 check of a numeric/alphanumeric string."""
    converted = []
    for char in value:
        if char.isdigit():
            converted.append(char)
        elif char.isalpha():
            converted.append(str(ord(char.upper()) - ord("A") + 10))
    try:
        return int("".join(converted)) % 97
    except ValueError:
        return 0


def _is_belgian_structured_reference(digits: str) -> bool:
    """Belgian mod 97 check: ``int(d[:10]) % 97`` equals the last 2 digits."""
    if not re.fullmatch(r"\d{12}", digits):
        return False
    remainder = int(digits[:10]) % 97
    if remainder == 0:
        # A zero remainder is reported as 97 so the check digits stay 2-digit.
        remainder = 97
    return remainder == int(digits[10:])


def split_street_and_number(street: str) -> tuple[str, str]:
    """Split a street string into ``(street_name, building_number)``.

    ``"Rue de la Loi 42"`` -> ``("Rue de la Loi", "42")``,
    ``"42 Main St"`` -> ``("Main St", "42")``,
    ``"Main St"`` -> ``("Main St", "")``.
    Both parts are sanitized with the EPC latin rules (``StrtNm`` max 70,
    ``BldgNb`` max 16).
    """
    if not street:
        return "", ""
    text = epc_sanitize_text(street, 140)
    if not text:
        return "", ""
    # Leading number: "42 Main St".
    match = re.match(r"^(\d+[A-Za-z]?)\s+(.+)$", text)
    if match:
        return match.group(2)[:70], match.group(1)[:16]
    # Trailing number: "Rue de la Loi 42".
    match = re.match(r"^(.*\S)\s+(\d+[A-Za-z]?)$", text)
    if match:
        return match.group(1)[:70], match.group(2)[:16]
    return text[:70], ""


def sanitize_ustrd(
    text: str, is_us: bool = False, preserve_be_payroll: bool = False
) -> str:
    """Sanitize unstructured remittance text (<Ustrd>, max 140 chars)."""
    if not text:
        return ""
    text = epc_transliterate(text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = EPC_USTRD_RE.sub("", text)
    # '&' is not allowed by banks but '+' is: transliterate before the
    # United States character strip removes it again.
    text = text.replace("&", "+")
    if is_us:
        text = US_DISALLOWED_RE.sub("", text)
    text = re.sub(" +", " ", text).strip()
    protected = preserve_be_payroll and text.startswith("/A/ ")
    while "//" in text:
        text = text.replace("//", "/")
    if not protected:
        text = text.strip("/")
    return text[:140]


def sanitize_us_instr_id(text: str) -> str:
    """Sanitize a <InstrId> for Bank of America transfers (max 35 chars)."""
    if not text:
        return ""
    return US_DISALLOWED_RE.sub("", text)[:35]


def detect_structured_reference(memo: str, creditor_iban: str = "") -> dict | None:
    """Detect a structured creditor reference in ``memo``.

    Returns ``{"cd", "issr", "ref"}``, ``{"prtry", "ref"}`` or ``None``.
    """
    if not memo:
        return None
    cleaned = re.sub(r"\s+", "", memo)
    iban = normalize_iban(creditor_iban)
    # 1. Belgian structured communication (BBA).
    match = BBA_RE.match(cleaned)
    digits = ""
    if match:
        digits = "".join(match.groups())
    elif re.fullmatch(r"\d{12}", cleaned):
        digits = cleaned
    if digits and _is_belgian_structured_reference(digits):
        return {"cd": "SCOR", "issr": "BBA", "ref": digits}
    # 2. Swiss QR-IBAN amount/reference.
    if is_swiss_qr_iban(iban) and re.fullmatch(r"\d{1,27}", cleaned):
        return {"prtry": "QRR", "ref": cleaned.zfill(27)}
    # 3. ISO 11649 RF creditor reference.
    upper = cleaned.upper()
    if ISO_11649_RE.match(upper):
        body = upper[4:] + upper[:4]
        if mod_97(body) == 1:
            return {"cd": "SCOR", "issr": "ISO", "ref": upper}
    # 4. Nordic creditor references.
    if iban[:2] in NORDIC_COUNTRIES and re.fullmatch(r"\d{4,25}", cleaned):
        return {"cd": "SCOR", "ref": cleaned}
    return None


def validate_bic_format(bic: str) -> str:
    """Return the cleaned BIC or raise ``ValueError`` when it is invalid.

    A BIC is 8 or 11 characters: 6-char codes are rejected.
    """
    cleaned = re.sub(r"\s+", "", bic or "").upper()
    if not cleaned:
        return ""
    if not BIC_RE.match(cleaned):
        raise ValueError(
            f"Invalid BIC code '{bic}': a BIC must have 8 or 11 characters."
        )
    return cleaned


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