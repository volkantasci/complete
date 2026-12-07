# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Clean-room EPC SEPA Direct Debit validation, sanitization, and ISO 20022 XML helpers."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape

from lxml import etree
from odoo.exceptions import UserError, ValidationError


def _fmt(msg: str, **kwargs) -> str:
    return msg % kwargs if kwargs else msg


PAIN_008_02 = "pain.008.001.02"
PAIN_008_08 = "pain.008.001.08"
NORDIC_CUST_COUNTRIES = frozenset({"SE", "FI", "DK", "NO"})
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"

_CREDITOR_ID_RE = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Za-z0-9]{3}.{1,28}$")
_EPC_ALLOWED_RE = re.compile(r"[A-Za-z0-9 /\-?:().,'+]")

_EXTRA_TRANSLIT = {
    "ß": "ss",
    "ẞ": "SS",
    "æ": "ae",
    "Æ": "AE",
    "œ": "oe",
    "Œ": "OE",
    "ø": "o",
    "Ø": "O",
    "đ": "d",
    "Đ": "D",
    "ð": "d",
    "Ð": "D",
    "þ": "th",
    "Þ": "TH",
    "ł": "l",
    "Ł": "L",
    "ı": "i",
    "İ": "I",
    "€": "EUR",
    "&": "+",
    "_": "-",
    "[": "(",
    "]": ")",
    "{": "(",
    "}": ")",
    ";": ",",
    "!": ".",
    # Greek
    "Α": "A",
    "Β": "B",
    "Γ": "G",
    "Δ": "D",
    "Ε": "E",
    "Ζ": "Z",
    "Η": "I",
    "Θ": "TH",
    "Ι": "I",
    "Κ": "K",
    "Λ": "L",
    "Μ": "M",
    "Ν": "N",
    "Ξ": "X",
    "Ο": "O",
    "Π": "P",
    "Ρ": "R",
    "Σ": "S",
    "Τ": "T",
    "Υ": "Y",
    "Φ": "F",
    "Χ": "CH",
    "Ψ": "PS",
    "Ω": "O",
    "α": "a",
    "β": "b",
    "γ": "g",
    "δ": "d",
    "ε": "e",
    "ζ": "z",
    "η": "i",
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
    "σ": "s",
    "ς": "s",
    "τ": "t",
    "υ": "y",
    "φ": "f",
    "χ": "ch",
    "ψ": "ps",
    "ω": "o",
    # Cyrillic
    "А": "A",
    "Б": "B",
    "В": "V",
    "Г": "G",
    "Д": "D",
    "Е": "E",
    "Ё": "E",
    "Ж": "ZH",
    "З": "Z",
    "И": "I",
    "Й": "Y",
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
    "Х": "KH",
    "Ц": "TS",
    "Ч": "CH",
    "Ш": "SH",
    "Щ": "SHCH",
    "Ъ": "",
    "Ы": "Y",
    "Ь": "",
    "Э": "E",
    "Ю": "YU",
    "Я": "YA",
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "y",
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
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}


def validate_creditor_identifier(value: str) -> str:
    """Validate an EPC AT-02 SEPA Creditor Identifier using ISO 7064 Mod 97-10."""
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 35:
        raise ValidationError(_fmt("SEPA Creditor Identifier must contain at most 35 characters."))
    if not _CREDITOR_ID_RE.match(cleaned):
        raise ValidationError(
            _fmt(
                "Invalid SEPA Creditor Identifier format '%(val)s'. Expected 2-letter ISO "
                "country code, 2 check digits, 3-character business code, and national identifier.",
                val=cleaned,
            )
        )
    country_code = cleaned[:2]
    check_digits = int(cleaned[2:4])
    national_part = re.sub(r"[^A-Za-z0-9]", "", cleaned[7:]).upper()
    if not national_part:
        raise ValidationError(
            _fmt("SEPA Creditor Identifier must include an alphanumeric national identifier.")
        )
    reordered = f"{national_part}{country_code}00"
    numeric_parts = [str(ord(ch) - 55) if ch.isalpha() else ch for ch in reordered]
    remainder = int("".join(numeric_parts)) % 97
    expected = 98 - remainder
    if expected != check_digits:
        raise ValidationError(
            _fmt(
                "SEPA Creditor Identifier '%(val)s' failed the ISO 7064 Mod 97-10 checksum "
                "(expected check digits %(exp)02d).",
                val=cleaned,
                exp=expected,
            )
        )
    return cleaned


def sanitize_sepa_text(text: str | None, max_bytes: int = 70, xml_escape_limit: bool = True) -> str:
    """Transliterate and trim arbitrary text to EPC SEPA-safe Latin ASCII."""
    if not text:
        return ""
    mapped = "".join(_EXTRA_TRANSLIT.get(ch, ch) for ch in str(text))
    decomposed = unicodedata.normalize("NFKD", mapped)
    no_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    filtered = "".join(ch if _EPC_ALLOWED_RE.match(ch) else " " for ch in no_marks)
    compact = re.sub(r"/{2,}", "/", filtered)
    compact = re.sub(r"\s+", " ", compact).strip().strip("/").strip()
    if not max_bytes or max_bytes <= 0:
        return compact
    result_chars = []
    used_bytes = 0
    for ch in compact:
        sample = xml_escape(ch, {"'": "&apos;", '"': "&quot;"}) if xml_escape_limit else ch
        cost = len(sample.encode("utf-8"))
        if used_bytes + cost > max_bytes:
            break
        result_chars.append(ch)
        used_bytes += cost
    return "".join(result_chars).strip().strip("/").strip()


def split_street_and_number(street: str | None) -> tuple[str, str]:
    """Split a street string into (street_name, building_number) when cleanly separable."""
    raw = (street or "").strip()
    if not raw:
        return "", ""
    # Trailing house number (e.g. "Avenue Louise 240", "Meir 48A")
    m_end = re.match(r"^(.*\S)\s+(\d+[A-Za-z0-9/\-]{0,12})$", raw)
    if m_end:
        return m_end.group(1), m_end.group(2)
    # Leading house number (e.g. "12 Rue de Rivoli")
    m_start = re.match(r"^(\d+[A-Za-z0-9/\-]{0,12})[,\s]+(\S.*)$", raw)
    if m_start:
        return m_start.group(2), m_start.group(1)
    return raw, ""


def mask_iban(iban: str | None) -> str:
    """Mask all IBAN characters except the trailing four alphanumeric digits."""
    clean = re.sub(r"\s+", "", iban or "")
    if len(clean) <= 4:
        return clean
    return ("*" * (len(clean) - 4)) + clean[-4:]


def _sub(parent, tag: str, text: str | None = None, **attrib):
    el = etree.SubElement(parent, tag, **attrib)
    if text is not None:
        el.text = text
    return el


def _append_agent_bic(parent, partner_bank_rec, version: str):
    agent = _sub(parent, "FinInstnId")
    raw_bic = getattr(partner_bank_rec, "bank_bic", None) or ""
    if not raw_bic and hasattr(partner_bank_rec, "bank_id") and partner_bank_rec.bank_id:
        raw_bic = getattr(partner_bank_rec.bank_id, "bic", None) or ""
    bic = re.sub(r"\s+", "", raw_bic).upper()
    if bic:
        tag = "BICFI" if version == PAIN_008_08 else "BIC"
        _sub(agent, tag, bic)
    else:
        othr = _sub(agent, "Othr")
        _sub(othr, "Id", "NOTPROVIDED")


def _append_structured_address(parent, partner, role_label: str):
    if not partner.city or not partner.country_id:
        raise UserError(
            _fmt(
                "%(role)s '%(name)s' must have both City and Country populated "
                "for ISO 20022 pain.008.001.08 structured postal addresses.",
                role=role_label,
                name=partner.display_name,
            )
        )
    addr = _sub(parent, "PstlAdr")
    street_name, bldg_nb = split_street_and_number(partner.street)
    if street_name:
        _sub(addr, "StrtNm", sanitize_sepa_text(street_name, 70))
    if bldg_nb:
        _sub(addr, "BldgNb", sanitize_sepa_text(bldg_nb, 16))
    if partner.zip:
        _sub(addr, "PstCd", sanitize_sepa_text(partner.zip, 16))
    _sub(addr, "TwnNm", sanitize_sepa_text(partner.city, 35))
    if partner.state_id:
        _sub(addr, "CtrySubDvsn", sanitize_sepa_text(partner.state_id.name, 35))
    _sub(addr, "Ctry", partner.country_id.code.upper())


def _append_unstructured_address(parent, partner):
    lines = []
    street_joined = " ".join(p for p in (partner.street, partner.street2) if p)
    if street_joined:
        lines.append(sanitize_sepa_text(street_joined, 70))
    city_joined = " ".join(p for p in (partner.zip, partner.city) if p)
    if city_joined:
        lines.append(sanitize_sepa_text(city_joined, 70))
    if not partner.country_id and not lines:
        return
    addr = _sub(parent, "PstlAdr")
    if partner.country_id:
        _sub(addr, "Ctry", partner.country_id.code.upper())
    for adr_line in lines[:2]:
        if adr_line:
            _sub(addr, "AdrLine", adr_line)


def build_pain008_xml(
    payments,
    version: str,
    collection_date,
    batch_booking: bool = False,
    msg_id: str | None = None,
    now_dt: datetime | None = None,
) -> bytes:
    """Build a UTF-8 ISO 20022 Customer Direct Debit Initiation XML document."""
    if version not in (PAIN_008_02, PAIN_008_08):
        raise UserError(_fmt("Unsupported SEPA Pain version '%(ver)s'.", ver=version))
    if not payments:
        raise UserError(_fmt("At least one payment is required to generate a SEPA XML file."))

    company = payments[0].company_id
    creditor_id = (company.sdd_creditor_identifier or "").strip()
    if not creditor_id:
        raise UserError(
            _fmt(
                "Company '%(comp)s' has no SEPA Creditor Identifier configured "
                "in Accounting Settings.",
                comp=company.display_name,
            )
        )
    validate_creditor_identifier(creditor_id)

    stamp_dt = now_dt or datetime.utcnow()
    resolved_msg_id = sanitize_sepa_text(
        msg_id or f"SDD{stamp_dt.strftime('%Y%m%d%H%M%S')}", 35, xml_escape_limit=False
    )
    ns = f"urn:iso:std:iso:20022:tech:xsd:{version}"
    nsmap = {None: ns, "xsi": XSI_NS}
    doc = etree.Element("Document", nsmap=nsmap)
    root = _sub(doc, "CstmrDrctDbtInitn")

    total_sum = sum(pay.amount for pay in payments)
    grp_hdr = _sub(root, "GrpHdr")
    _sub(grp_hdr, "MsgId", resolved_msg_id)
    _sub(grp_hdr, "CreDtTm", stamp_dt.strftime("%Y-%m-%dT%H:%M:%S"))
    _sub(grp_hdr, "NbOfTxs", str(len(payments)))
    _sub(grp_hdr, "CtrlSum", f"{total_sum:.2f}")

    initg_pty = _sub(grp_hdr, "InitgPty")
    _sub(initg_pty, "Nm", sanitize_sepa_text(company.name, 70) or "Company")
    initg_othr = _sub(_sub(_sub(initg_pty, "Id"), "OrgId"), "Othr")
    _sub(initg_othr, "Id", creditor_id)
    fiscal_code = (company.account_fiscal_country_id.code or company.country_id.code or "").upper()
    if fiscal_code in NORDIC_CUST_COUNTRIES:
        _sub(_sub(initg_othr, "SchmeNm"), "Cd", "CUST")

    # Group payments by bank journal preserving insertion order
    by_journal = {}
    for pay in payments:
        by_journal.setdefault(pay.journal_id, []).append(pay)

    coll_date_str = collection_date.strftime("%Y-%m-%d")
    for j_idx, (journal, j_payments) in enumerate(by_journal.items(), start=1):
        creditor_bank = journal.bank_account_id
        if not creditor_bank or creditor_bank.account_type != "iban":
            raise UserError(
                _fmt(
                    "Bank journal '%(journal)s' must have a valid IBAN account for SEPA export.",
                    journal=journal.display_name,
                )
            )
        schemes = {p.mandate_id.sdd_scheme or "CORE" for p in j_payments if p.mandate_id}
        if len(schemes) != 1:
            raise UserError(
                _fmt(
                    "All SEPA Direct Debit payments in a single block must use "
                    "the same scheme (CORE or B2B)."
                )
            )
        scheme = next(iter(schemes))
        j_sum = sum(p.amount for p in j_payments)

        pmt_inf = _sub(root, "PmtInf")
        _sub(
            pmt_inf,
            "PmtInfId",
            sanitize_sepa_text(f"{resolved_msg_id}/{j_idx}", 35, xml_escape_limit=False),
        )
        _sub(pmt_inf, "PmtMtd", "DD")
        _sub(pmt_inf, "BtchBookg", "true" if batch_booking else "false")
        _sub(pmt_inf, "NbOfTxs", str(len(j_payments)))
        _sub(pmt_inf, "CtrlSum", f"{j_sum:.2f}")

        pmt_tp = _sub(pmt_inf, "PmtTpInf")
        _sub(_sub(pmt_tp, "SvcLvl"), "Cd", "SEPA")
        _sub(_sub(pmt_tp, "LclInstrm"), "Cd", scheme)
        _sub(pmt_tp, "SeqTp", "RCUR")
        _sub(pmt_inf, "ReqdColltnDt", coll_date_str)

        cdtr = _sub(pmt_inf, "Cdtr")
        _sub(cdtr, "Nm", sanitize_sepa_text(company.name, 70) or "Creditor")
        if version == PAIN_008_08:
            _append_structured_address(cdtr, company.partner_id, _fmt("Creditor company"))

        cdtr_acct = _sub(pmt_inf, "CdtrAcct")
        _sub(
            _sub(cdtr_acct, "Id"),
            "IBAN",
            re.sub(r"\s+", "", creditor_bank.sanitized_account_number or ""),
        )
        _append_agent_bic(_sub(pmt_inf, "CdtrAgt"), creditor_bank, version)

        schme_othr = _sub(_sub(_sub(_sub(pmt_inf, "CdtrSchmeId"), "Id"), "PrvtId"), "Othr")
        _sub(schme_othr, "Id", creditor_id)
        _sub(_sub(schme_othr, "SchmeNm"), "Prtry", "SEPA")

        for pay in j_payments:
            mandate = pay.mandate_id
            if not mandate or mandate.state == "revoked":
                raise UserError(
                    _fmt(
                        "Payment '%(name)s' references a missing or revoked SEPA mandate.",
                        name=pay.display_name,
                    )
                )
            debtor_bank = mandate.partner_bank_id
            if not debtor_bank or debtor_bank.account_type != "iban":
                raise UserError(
                    _fmt(
                        "Mandate '%(ref)s' must reference a valid customer IBAN account.",
                        ref=mandate.name,
                    )
                )
            if pay.currency_id.name != "EUR":
                raise UserError(
                    _fmt(
                        "Payment '%(name)s' uses currency %(curr)s; "
                        "SEPA Direct Debit requires EUR.",
                        name=pay.display_name,
                        curr=pay.currency_id.name,
                    )
                )
            debtor_partner = mandate.partner_id
            holder = (
                getattr(debtor_bank, "account_holder_name", None)
                or getattr(debtor_bank, "acc_holder_name", None)
                or debtor_partner.name
                or debtor_partner.parent_id.name
                or "Debtor"
            )

            tx_inf = _sub(pmt_inf, "DrctDbtTxInf")
            pmt_id = _sub(tx_inf, "PmtId")
            end_to_end = sanitize_sepa_text(pay.name or f"PAY-{pay.id}", 35) or f"PAY-{pay.id}"
            _sub(pmt_id, "EndToEndId", end_to_end)
            _sub(tx_inf, "InstdAmt", f"{pay.amount:.2f}", Ccy="EUR")

            mndt_info = _sub(_sub(tx_inf, "DrctDbtTx"), "MndtRltdInf")
            _sub(mndt_info, "MndtId", sanitize_sepa_text(mandate.name, 35) or str(mandate.id))
            _sub(mndt_info, "DtOfSgntr", mandate.start_date.strftime("%Y-%m-%d"))

            _append_agent_bic(_sub(tx_inf, "DbtrAgt"), debtor_bank, version)

            dbtr = _sub(tx_inf, "Dbtr")
            _sub(dbtr, "Nm", sanitize_sepa_text(holder, 70) or "Debtor")
            if version == PAIN_008_08:
                _append_structured_address(dbtr, debtor_partner, _fmt("Customer"))
            else:
                _append_unstructured_address(dbtr, debtor_partner)
            if mandate.sdd_debtor_id_code:
                container_tag = "OrgId" if debtor_partner.is_company else "PrvtId"
                d_othr = _sub(_sub(_sub(dbtr, "Id"), container_tag), "Othr")
                _sub(d_othr, "Id", sanitize_sepa_text(mandate.sdd_debtor_id_code, 35))

            dbtr_acct = _sub(tx_inf, "DbtrAcct")
            _sub(
                _sub(dbtr_acct, "Id"),
                "IBAN",
                re.sub(r"\s+", "", debtor_bank.sanitized_account_number or ""),
            )

            if pay.memo:
                clean_memo = sanitize_sepa_text(pay.memo, 140)
                if clean_memo:
                    _sub(_sub(tx_inf, "RmtInf"), "Ustrd", clean_memo)

    return etree.tostring(doc, xml_declaration=True, encoding="utf-8", pretty_print=True)
