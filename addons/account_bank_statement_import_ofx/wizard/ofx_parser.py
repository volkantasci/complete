# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import codecs
import hashlib
import html
import re
import unicodedata
from datetime import date


class OFXParseError(ValueError):
    """Raised when an OFX/QFX file cannot be read as a bank statement."""


def is_ofx(data_file):
    """Return True when the uploaded bytes look like an OFX v1/v2 or QFX file."""
    header = data_file[:1024]
    return b"OFXHEADER" in header.upper() or bool(
        re.search(rb"<\s*ofx[\s>]", header, re.IGNORECASE)
    )


def _declared_codecs(data_file):
    head = data_file[:4096].decode("latin-1", "ignore")
    codecs_found = []
    encoding = re.search(r"ENCODING\s*:\s*([^\s<]+)", head, re.IGNORECASE)
    charset = re.search(r"CHARSET\s*:\s*([^\s<]+)", head, re.IGNORECASE)
    values = [
        encoding.group(1) if encoding else None,
        charset.group(1) if charset else None,
    ]
    for value in values:
        if not value:
            continue
        value = value.strip().strip('"').strip("'")
        upper = value.upper()
        if upper in ("USASCII", "ASCII"):
            candidate = "ascii"
        elif upper in ("UTF-8", "UTF8", "UNICODE"):
            candidate = "utf-8-sig"
        elif value.isdigit():
            candidate = f"cp{value}"
        else:
            candidate = value
        try:
            codecs.lookup(candidate)
        except LookupError:
            continue
        codecs_found.append(candidate)
    return codecs_found


def decode_ofx(data_file):
    """Decode OFX bytes, honouring the file encoding before falling back to cp1252."""
    candidates = ["utf-8-sig", *_declared_codecs(data_file), "cp1252"]
    seen = set()
    for codec in candidates:
        if codec in seen:
            continue
        seen.add(codec)
        try:
            text = data_file.decode(codec)
        except (UnicodeDecodeError, LookupError):
            continue
        if codec != "utf-8-sig":
            text = (
                unicodedata.normalize("NFKD", text)
                .encode("ascii", "ignore")
                .decode("ascii")
            )
        return text
    raise OFXParseError(
        "The bank statement file could not be decoded with its declared encoding."
    )


def _leaf_value(text, tag):
    prefix = r"(?:[A-Za-z0-9_.-]+:)?"
    tag_re = re.escape(tag)
    pattern = (
        rf"<\s*{prefix}{tag_re}\b[^>]*>(.*?)"
        rf"(?:<\s*/\s*{prefix}{tag_re}\s*>|(?=<|$))"
    )
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    value = html.unescape(match.group(1)).strip()
    return value or None


def _blocks(text, tag):
    prefix = r"(?:[A-Za-z0-9_.-]+:)?"
    tag_re = re.escape(tag)
    pattern = (
        rf"<\s*{prefix}{tag_re}\b[^>]*>(.*?)"
        rf"<\s*/\s*{prefix}{tag_re}\s*>"
    )
    return re.findall(pattern, text, re.IGNORECASE | re.DOTALL)


def _statement_blocks(text):
    prefix = r"(?:[A-Za-z0-9_.-]+:)?"
    pattern = (
        rf"<\s*{prefix}(STMTRS|CCSTMTRS)\b[^>]*>(.*?)"
        rf"<\s*/\s*{prefix}\1\s*>"
    )
    return [
        (match.group(1).upper(), match.group(2))
        for match in re.finditer(pattern, text, re.IGNORECASE | re.DOTALL)
    ]


def _parse_amount(value, label="amount"):
    if value is None:
        raise OFXParseError(f"Missing {label} in the OFX file.")
    cleaned = value.replace(",", "").replace(" ", "").strip()
    if not cleaned:
        raise OFXParseError(f"Missing {label} in the OFX file.")
    try:
        return float(cleaned)
    except ValueError as exc:
        raise OFXParseError(f"Invalid {label} '{value}' in the OFX file.") from exc


def _parse_date(value, label="date"):
    if not value:
        raise OFXParseError(f"Missing {label} in the OFX file.")
    match = re.match(r"\s*(\d{4})(\d{2})(\d{2})", value)
    if not match:
        raise OFXParseError(f"Invalid OFX {label} '{value}'.")
    year, month, day = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise OFXParseError(f"Invalid OFX {label} '{value}'.") from exc


def _parse_transaction(block, index):
    trntype = _leaf_value(block, "TRNTYPE")
    posted = _leaf_value(block, "DTPOSTED")
    amount = _parse_amount(_leaf_value(block, "TRNAMT"), "transaction amount")
    transaction_date = _parse_date(posted, "transaction date")
    fitid = _leaf_value(block, "FITID")
    name = _leaf_value(block, "NAME")
    memo = _leaf_value(block, "MEMO")
    checknum = _leaf_value(block, "CHECKNUM")
    payee_account = None
    for tag in ("BANKACCTTO", "CCACCTTO"):
        account_blocks = _blocks(block, tag)
        if account_blocks:
            payee_account = _leaf_value(account_blocks[0], "ACCTID")
            if payee_account:
                break
    payment_ref = name or memo or trntype or "/"
    values = {
        "date": transaction_date,
        "amount": amount,
        "payment_ref": payment_ref,
    }
    if name:
        values["partner_name"] = name
    if memo and name:
        values["narration"] = memo
    if trntype:
        values["transaction_type"] = trntype
    if checknum:
        values["ref"] = checknum
    if payee_account:
        values["account_number"] = payee_account
    if fitid:
        values["unique_import_id"] = fitid
    else:
        digest = hashlib.sha1(
            f"{posted}|{amount:.6f}|{name or ''}|{memo or ''}|{index}".encode()
        ).hexdigest()
        values["unique_import_id"] = f"ofx-{digest[:24]}"
    return values


def _parse_statement(block):
    account_number = None
    for tag in ("BANKACCTFROM", "CCACCTFROM"):
        account_blocks = _blocks(block, tag)
        if account_blocks:
            account_number = _leaf_value(account_blocks[0], "ACCTID")
            if account_number:
                break
    currency_code = _leaf_value(block, "CURDEF")
    ledger_balance = None
    ledger_blocks = _blocks(block, "LEDGERBAL")
    if ledger_blocks:
        balance_amount = _leaf_value(ledger_blocks[0], "BALAMT")
        if balance_amount is not None:
            ledger_balance = _parse_amount(balance_amount, "ledger balance")
    list_blocks = _blocks(block, "BANKTRANLIST")
    source = list_blocks[0] if list_blocks else block
    transaction_blocks = _blocks(source, "STMTTRN")
    if not transaction_blocks and list_blocks:
        transaction_blocks = _blocks(block, "STMTTRN")
    transactions = [
        _parse_transaction(transaction_block, index)
        for index, transaction_block in enumerate(transaction_blocks, start=1)
    ]
    statement_date = None
    if transactions:
        statement_date = max(transaction["date"] for transaction in transactions)
    else:
        end_date = _leaf_value(source, "DTEND")
        if end_date:
            statement_date = _parse_date(end_date, "statement end date")
    total = sum(transaction["amount"] for transaction in transactions)
    values = {
        "name": account_number or "OFX import",
        "date": statement_date,
        "transactions": transactions,
    }
    if ledger_balance is None:
        values["balance_start"] = 0.0
        values["balance_end_real"] = total
    else:
        values["balance_start"] = ledger_balance - total
        values["balance_end_real"] = ledger_balance
    return values, currency_code, account_number


def parse_ofx(data_file):
    """Parse OFX v1 SGML, OFX v2 XML or QFX bytes into OCA statement values."""
    text = decode_ofx(data_file)
    blocks = _statement_blocks(text)
    if not blocks:
        raise OFXParseError("No bank statement section was found in the OFX file.")
    grouped = {}
    order = []
    for _tag, block in blocks:
        statement, currency_code, account_number = _parse_statement(block)
        key = (currency_code or "", account_number or "")
        if key not in grouped:
            grouped[key] = {
                "currency_code": currency_code,
                "account_number": account_number,
                "statements": [],
            }
            order.append(key)
        grouped[key]["statements"].append(statement)
    results = [
        (
            grouped[key]["currency_code"],
            grouped[key]["account_number"],
            grouped[key]["statements"],
        )
        for key in order
    ]
    if len(results) == 1:
        return results[0]
    return results
