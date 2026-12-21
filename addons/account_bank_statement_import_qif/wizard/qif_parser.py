# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import hashlib
import re
import unicodedata
from datetime import date

BANK_SECTIONS = {"bank", "cash", "ccard", "oth a", "oth l"}


class QIFParseError(ValueError):
    """Raised when a QIF file cannot be read as a bank statement."""


def is_qif(data_file):
    """Return True when the uploaded bytes contain a QIF !Type: header."""
    return bool(re.search(rb"!type:", data_file, re.IGNORECASE))


def decode_qif(data_file):
    for codec, normalize in (("utf-8-sig", False), ("cp1252", True)):
        try:
            text = data_file.decode(codec)
        except (UnicodeDecodeError, LookupError):
            continue
        if normalize:
            text = (
                unicodedata.normalize("NFKD", text)
                .encode("ascii", "ignore")
                .decode("ascii")
            )
        return text
    raise QIFParseError(
        "The bank statement file could not be decoded with its declared encoding."
    )


def _parse_date(value, date_format):
    if not value:
        raise QIFParseError("Missing transaction date in the QIF file.")
    match = re.match(
        r"^\s*(\d{1,2})([/\-.])(\d{1,2})(?:'|[/\-.])(\d{2,4})\s*$",
        value,
    )
    if not match:
        raise QIFParseError(f"Invalid date '{value}' in the QIF file.")
    first, _separator, second, year_text = match.groups()
    if len(year_text) == 2:
        year = int(year_text)
        year += 2000 if year < 70 else 1900
    else:
        year = int(year_text)
    if date_format == "month_first":
        month, day = int(first), int(second)
    else:
        day, month = int(first), int(second)
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise QIFParseError(f"Invalid date '{value}' in the QIF file.") from exc


def _parse_amount(value, decimal_point):
    if value is None:
        raise QIFParseError("Missing transaction amount in the QIF file.")
    cleaned = value.replace(" ", "").strip()
    if not cleaned:
        raise QIFParseError("Missing transaction amount in the QIF file.")
    if decimal_point == ",":
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError as exc:
        raise QIFParseError(f"Invalid amount '{value}' in the QIF file.") from exc


def parse_qif_statements(data_file, decimal_point=".", date_format="day_first"):
    """Parse QIF bytes into a list holding one OCA statement dictionary."""
    text = decode_qif(data_file)
    if date_format not in ("month_first", "day_first"):
        date_format = "day_first"
    if decimal_point not in (".", ","):
        decimal_point = "."
    records = []
    record = []
    current_section = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("!"):
            header = line[1:].strip().lower()
            if header.startswith("type:"):
                current_section = header.split(":", 1)[1].strip()
            elif header.startswith("account"):
                current_section = None
            record = []
            continue
        if line == "^":
            if record and current_section in BANK_SECTIONS:
                records.append(record)
            record = []
            continue
        record.append((line[0], line[1:].strip()))
    if record and current_section in BANK_SECTIONS:
        records.append(record)
    transactions = []
    for index, record in enumerate(records, start=1):
        fields = {}
        for field, value in record:
            if field in ("D", "T", "U", "P", "M", "N"):
                fields[field] = value
        transaction_date = _parse_date(fields.get("D"), date_format)
        amount = _parse_amount(fields.get("T", fields.get("U")), decimal_point)
        payee = fields.get("P") or ""
        memo = fields.get("M") or ""
        number = fields.get("N") or ""
        payment_ref = payee or memo or number or "/"
        values = {
            "date": transaction_date,
            "amount": amount,
            "payment_ref": payment_ref,
        }
        if payee:
            values["partner_name"] = payee
        if memo and payee:
            values["narration"] = memo
        if number:
            values["ref"] = number
        digest = hashlib.sha1(
            f"{transaction_date.isoformat()}|{amount:.6f}|{payee}|{memo}|{number}|{index}"
            .encode()
        ).hexdigest()
        values["unique_import_id"] = f"qif-{digest[:24]}"
        transactions.append(values)
    if not transactions:
        return []
    total = sum(transaction["amount"] for transaction in transactions)
    statement_date = max(transaction["date"] for transaction in transactions)
    return [
        {
            "name": "QIF import",
            "date": statement_date,
            "balance_start": 0.0,
            "balance_end_real": total,
            "transactions": transactions,
        }
    ]
