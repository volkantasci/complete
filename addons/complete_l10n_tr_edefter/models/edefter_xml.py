# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""GİB e-Defter XBRL-GL XML builders, ZIP packager, and offline XSD + Schematron validators.

Implements the official Turkish Revenue Administration (GİB) e-Defter XBRL-GL 2006-10-25
specification for all five statutory period files:
- Yevmiye Defteri (`Y`): `<edefter:defter>` (`entriesType=journal`)
- Büyük Defter / Kebir (`K`): `<edefter:defter>` (`entriesType=ledger`)
- Yevmiye Beratı (`YB`): `<edefter:berat>` (`entriesType=journal`)
- Kebir Beratı (`KB`): `<edefter:berat>` (`entriesType=ledger`)
- Defter Raporu Beratı (`DR`): `<edefter:defterraporu>` (`entriesType=trialbalance`)
"""

from __future__ import annotations

import base64
import hashlib
import io
import re
import uuid
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from lxml import etree

NS_EDEFTER = "http://www.edefter.gov.tr"
NS_DS = "http://www.w3.org/2000/09/xmldsig#"
NS_XADES = "http://uri.etsi.org/01903/v1.3.2#"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
NS_XBRLI = "http://www.xbrl.org/2003/instance"
NS_LINK = "http://www.xbrl.org/2003/linkbase"
NS_XLINK = "http://www.w3.org/1999/xlink"
NS_GL_COR = "http://www.xbrl.org/int/gl/cor/2006-10-25"
NS_GL_BUS = "http://www.xbrl.org/int/gl/bus/2006-10-25"
NS_GL_MUC = "http://www.xbrl.org/int/gl/muc/2006-10-25"
NS_GL_PLT = "http://www.xbrl.org/int/gl/plt/2006-10-25"
NS_ISO4217 = "http://www.xbrl.org/2003/iso4217"
NS_ISO639 = "http://www.xbrl.org/2005/iso639"

NSMAP_ROOT = {
    "edefter": NS_EDEFTER,
    "ds": NS_DS,
    "xades": NS_XADES,
    "xsi": NS_XSI,
}
NSMAP_XBRL = {
    "gl-bus": NS_GL_BUS,
    "gl-cor": NS_GL_COR,
    "gl-muc": NS_GL_MUC,
    "gl-plt": NS_GL_PLT,
    "iso4217": NS_ISO4217,
    "iso639": NS_ISO639,
    "link": NS_LINK,
    "xbrli": NS_XBRLI,
    "xlink": NS_XLINK,
}
NSMAP_XPATH = {
    "edefter": NS_EDEFTER,
    "ds": NS_DS,
    "xades": NS_XADES,
    "xbrli": NS_XBRLI,
    "gl-cor": NS_GL_COR,
    "gl-bus": NS_GL_BUS,
    "gl-muc": NS_GL_MUC,
    "gl-plt": NS_GL_PLT,
}

# Five statutory tax-detail main accounts required in every standard Berat (GİB 08.08.2017 rule).
BERAT_TAX_DETAIL_ACCOUNTS = (
    ("391", "Hesaplanan KDV"),
    ("191", "İndirilecek KDV"),
    ("600", "Yurt İçi Satışlar"),
    ("601", "Yurt Dışı Satışlar"),
    ("602", "Diğer Gelirler Hesabı"),
)

AMOUNT_2DP_RE = re.compile(r"^[0-9]+(\.[0-9]{1,2})?$")
UUID_RE = re.compile(
    r"^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$"
)
VKN_TCKN_RE = re.compile(r"^[0-9]{10,11}$")

XSD_DIR = Path(__file__).resolve().parents[1] / "data" / "xsd"


def qname(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"


def fmt_amount(value: float | Decimal | int) -> str:
    """Format a non-negative monetary amount with at most 2 decimal places per GİB Schematron."""
    dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if dec < Decimal("0.00"):
        dec = abs(dec)
    text = f"{dec:.2f}"
    if text.endswith(".00"):
        return text[:-3]
    if text.endswith("0"):
        return text[:-1]
    return text


def fmt_rate(value: float | Decimal) -> str:
    """Format an exchange rate cleanly (positive decimal, up to 6 decimals)."""
    dec = Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    text = f"{dec:.6f}".rstrip("0").rstrip(".")
    return text or "0"


def fmt_mb(byte_len: int) -> str:
    """Format byte length in megabytes rounded to 2 decimals (minimum 0.01)."""
    mb = Decimal(byte_len) / Decimal(1024 * 1024)
    rounded = mb.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded <= Decimal("0.00"):
        rounded = Decimal("0.01")
    return fmt_amount(rounded)


def build_edefter_filename(vkn: str, period_code: str, doc_code: str, part_no: int = 0) -> str:
    """Return GİB canonical filename ``{VKN}-{YYYYMM}-{CODE}-{PART:06d}.xml``."""
    return f"{vkn}-{period_code}-{doc_code}-{part_no:06d}.xml"


def build_unique_id(prefix: str, period_code: str, part_no: int = 0) -> str:
    """Return GİB 15-character ``gl-cor:uniqueID`` (e.g. ``YEV202604000000``)."""
    return f"{prefix}{period_code}{part_no:06d}"


def compute_xbrl_sha256_b64(xbrl_el: etree._Element) -> str:
    """Compute canonical SHA-256 base64 digest of the ``<xbrli:xbrl>`` element."""
    c14n = etree.tostring(xbrl_el, method="c14n", with_comments=True)
    return base64.b64encode(hashlib.sha256(c14n).digest()).decode("ascii")


def serialize_xml(root: etree._Element, xslt_href: str) -> bytes:
    """Serialize an e-Defter root element as UTF-8 XML with GİB stylesheet PI."""
    body = etree.tostring(root, encoding="utf-8", pretty_print=True, xml_declaration=False)
    header = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<?xml-stylesheet type="text/xsl" href="{xslt_href}"?>\n'
    ).encode()
    return header + body


def build_single_xml_zip(xml_filename: str, xml_bytes: bytes) -> tuple[str, bytes]:
    """Create a GİB-compliant single-file ZIP whose basename matches the XML inside."""
    stem = xml_filename[:-4] if xml_filename.endswith(".xml") else xml_filename
    zip_name = f"{stem}.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(xml_filename, xml_bytes)
    return zip_name, buf.getvalue()


def build_edefter_bundle_zip(files: list[tuple[str, bytes]]) -> bytes:
    """Bundle individual GİB single-XML ``.zip`` archives into one period package ZIP."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for xml_filename, xml_bytes in files:
            inner_zip_name, inner_zip_bytes = build_single_xml_zip(xml_filename, xml_bytes)
            zf.writestr(inner_zip_name, inner_zip_bytes)
    return buf.getvalue()


def _sub(
    parent: etree._Element,
    ns: str | None,
    tag: str,
    text: str | None = None,
    attrib: dict[str, str] | None = None,
) -> etree._Element:
    name = qname(ns, tag) if ns else tag
    el = etree.SubElement(parent, name, attrib or {})
    if text is not None:
        el.text = str(text)
    return el


def _build_entity_information(
    parent: etree._Element,
    ctx: str,
    meta: dict[str, Any],
) -> None:
    """Build ``<gl-cor:entityInformation>`` satisfying all GİB Schematron rules."""
    ent = _sub(parent, NS_GL_COR, "entityInformation")

    # Phone (required)
    phone_el = _sub(ent, NS_GL_BUS, "entityPhoneNumber")
    _sub(phone_el, NS_GL_BUS, "phoneNumberDescription", "main", {"contextRef": ctx})
    _sub(phone_el, NS_GL_BUS, "phoneNumber", meta["phone"], {"contextRef": ctx})

    # Email (required)
    email_el = _sub(ent, NS_GL_BUS, "entityEmailAddressStructure")
    _sub(email_el, NS_GL_BUS, "entityEmailAddress", meta["email"], {"contextRef": ctx})

    # Organization identifier: 10-digit VKN -> 'Kurum Unvanı', 11-digit TCKN -> 'Adı Soyadı'
    title_desc = "Adı Soyadı" if len(meta["vkn"]) == 11 else "Kurum Unvanı"
    org_id = _sub(ent, NS_GL_BUS, "organizationIdentifiers")
    _sub(org_id, NS_GL_BUS, "organizationIdentifier", meta["company_name"], {"contextRef": ctx})
    _sub(org_id, NS_GL_BUS, "organizationDescription", title_desc, {"contextRef": ctx})

    # Optional branch pair (Schematron requires both 4-digit Şube No and Şube Adı >= 2 chars)
    if meta.get("branch_no") and meta.get("branch_name"):
        br_no = _sub(ent, NS_GL_BUS, "organizationIdentifiers")
        _sub(br_no, NS_GL_BUS, "organizationIdentifier", meta["branch_no"], {"contextRef": ctx})
        _sub(br_no, NS_GL_BUS, "organizationDescription", "Şube No", {"contextRef": ctx})
        br_name = _sub(ent, NS_GL_BUS, "organizationIdentifiers")
        _sub(br_name, NS_GL_BUS, "organizationIdentifier", meta["branch_name"], {"contextRef": ctx})
        _sub(br_name, NS_GL_BUS, "organizationDescription", "Şube Adı", {"contextRef": ctx})

    # Address (all 5 required elements in XSD sequence order)
    addr = _sub(ent, NS_GL_BUS, "organizationAddress")
    _sub(addr, NS_GL_BUS, "organizationBuildingNumber", meta["building_no"], {"contextRef": ctx})
    _sub(addr, NS_GL_BUS, "organizationAddressStreet", meta["street"], {"contextRef": ctx})
    if meta.get("street2"):
        _sub(addr, NS_GL_BUS, "organizationAddressStreet2", meta["street2"], {"contextRef": ctx})
    _sub(addr, NS_GL_BUS, "organizationAddressCity", meta["city"], {"contextRef": ctx})
    _sub(addr, NS_GL_BUS, "organizationAddressZipOrPostalCode", meta["zip"], {"contextRef": ctx})
    _sub(addr, NS_GL_BUS, "organizationAddressCountry", meta["country"], {"contextRef": ctx})

    # Website (required)
    web = _sub(ent, NS_GL_BUS, "entityWebSite")
    _sub(web, NS_GL_BUS, "webSiteURL", meta["website"], {"contextRef": ctx})

    # NACE activity code & fiscal year bounds (required)
    _sub(ent, NS_GL_BUS, "businessDescription", meta["nace_code"], {"contextRef": ctx})
    _sub(ent, NS_GL_BUS, "fiscalYearStart", meta["fiscal_year_start"], {"contextRef": ctx})
    _sub(ent, NS_GL_BUS, "fiscalYearEnd", meta["fiscal_year_end"], {"contextRef": ctx})

    # Certified accountant (SMMM / YMMM) (required)
    acc_info = _sub(ent, NS_GL_BUS, "accountantInformation")
    _sub(acc_info, NS_GL_BUS, "accountantName", meta["accountant_name"], {"contextRef": ctx})
    if meta.get("accountant_street") or meta.get("accountant_city"):
        acc_addr = _sub(acc_info, NS_GL_BUS, "accountantAddress")
        if meta.get("accountant_building_no"):
            _sub(
                acc_addr,
                NS_GL_BUS,
                "accountantBuildingNumber",
                meta["accountant_building_no"],
                {"contextRef": ctx},
            )
        if meta.get("accountant_street"):
            _sub(
                acc_addr,
                NS_GL_BUS,
                "accountantStreet",
                meta["accountant_street"],
                {"contextRef": ctx},
            )
        if meta.get("accountant_city"):
            _sub(
                acc_addr,
                NS_GL_BUS,
                "accountantCity",
                meta["accountant_city"],
                {"contextRef": ctx},
            )
        if meta.get("accountant_country"):
            _sub(
                acc_addr,
                NS_GL_BUS,
                "accountantCountry",
                meta["accountant_country"],
                {"contextRef": ctx},
            )
        if meta.get("accountant_zip"):
            _sub(
                acc_addr,
                NS_GL_BUS,
                "accountantZipOrPostalCode",
                meta["accountant_zip"],
                {"contextRef": ctx},
            )
    _sub(
        acc_info,
        NS_GL_BUS,
        "accountantEngagementTypeDescription",
        meta["accountant_contract"],
        {"contextRef": ctx},
    )
    if meta.get("accountant_phone") or meta.get("accountant_email"):
        acc_contact = _sub(acc_info, NS_GL_BUS, "accountantContactInformation")
        if meta.get("accountant_phone"):
            acc_phone = _sub(acc_contact, NS_GL_BUS, "accountantContactPhone")
            _sub(
                acc_phone,
                NS_GL_BUS,
                "accountantContactPhoneNumberDescription",
                "bookkeeper",
                {"contextRef": ctx},
            )
            _sub(
                acc_phone,
                NS_GL_BUS,
                "accountantContactPhoneNumber",
                meta["accountant_phone"],
                {"contextRef": ctx},
            )
        if meta.get("accountant_email"):
            acc_email = _sub(acc_contact, NS_GL_BUS, "accountantContactEmail")
            _sub(
                acc_email,
                NS_GL_BUS,
                "accountantContactEmailAddress",
                meta["accountant_email"],
                {"contextRef": ctx},
            )


def _build_xbrl_shell(
    root_el: etree._Element,
    ctx: str,
    meta: dict[str, Any],
    *,
    segment_uuid: str | None = None,
    segment_entry_count: int | None = None,
    segment_size_mb: str | None = None,
    vergi_detaysiz: bool = False,
) -> tuple[etree._Element, etree._Element]:
    """Create ``<xbrli:xbrl>`` with context, units, and empty ``<gl-cor:accountingEntries>``."""
    xbrl = etree.SubElement(
        root_el,
        qname(NS_XBRLI, "xbrl"),
        {
            qname(NS_XSI, "schemaLocation"): (
                "http://www.xbrl.org/int/gl/plt/2006-10-25 "
                "../xsd/2006-10-25/plt/case-c-b/gl-plt-2006-10-25.xsd"
            )
        },
        nsmap=NSMAP_XBRL,
    )
    _sub(
        xbrl,
        NS_LINK,
        "schemaRef",
        attrib={
            qname(NS_XLINK, "href"): "../xsd/2006-10-25/plt/case-c-b/gl-plt-2006-10-25.xsd",
            qname(NS_XLINK, "type"): "simple",
        },
    )

    context = _sub(xbrl, NS_XBRLI, "context", attrib={"id": ctx})
    entity = _sub(context, NS_XBRLI, "entity")
    _sub(
        entity,
        NS_XBRLI,
        "identifier",
        meta["vkn"],
        {"scheme": "http://www.gib.gov.tr"},
    )
    if segment_uuid is not None or segment_entry_count is not None or segment_size_mb is not None:
        seg = _sub(entity, NS_XBRLI, "segment")
        if segment_entry_count is not None:
            _sub(
                seg,
                NS_GL_BUS,
                "numberOfEntries",
                str(segment_entry_count),
                {"contextRef": ctx, "unitRef": "countable"},
            )
        if segment_uuid is not None:
            _sub(seg, NS_GL_COR, "uniqueID", segment_uuid, {"contextRef": ctx})
        if segment_size_mb is not None:
            _sub(
                seg,
                NS_GL_BUS,
                "measurableQuantity",
                segment_size_mb,
                {"contextRef": ctx, "unitRef": "countable"},
            )
        if vergi_detaysiz:
            _sub(seg, NS_GL_COR, "identifierAuthorityCode", "VERGI_DETAYSIZ", {"contextRef": ctx})

    period = _sub(context, NS_XBRLI, "period")
    _sub(period, NS_XBRLI, "instant", meta["creation_date"])

    unit_try = _sub(xbrl, NS_XBRLI, "unit", attrib={"id": "try"})
    _sub(unit_try, NS_XBRLI, "measure", "iso4217:TRY")

    unit_cnt = _sub(xbrl, NS_XBRLI, "unit", attrib={"id": "countable"})
    _sub(unit_cnt, NS_XBRLI, "measure", "xbrli:pure")

    entries = _sub(xbrl, NS_GL_COR, "accountingEntries")
    return xbrl, entries


def _build_document_info(
    entries_el: etree._Element,
    ctx: str,
    meta: dict[str, Any],
    *,
    entries_type: str,
    unique_id: str,
    comment: str,
    has_multicurrency: bool = False,
) -> None:
    doc = _sub(entries_el, NS_GL_COR, "documentInfo")
    _sub(doc, NS_GL_COR, "entriesType", entries_type, {"contextRef": ctx})
    _sub(doc, NS_GL_COR, "uniqueID", unique_id, {"contextRef": ctx})
    _sub(doc, NS_GL_COR, "language", "iso639:tr", {"contextRef": ctx})
    _sub(doc, NS_GL_COR, "creationDate", meta["creation_date"], {"contextRef": ctx})
    _sub(doc, NS_GL_BUS, "creator", meta["creator"], {"contextRef": ctx})
    _sub(doc, NS_GL_COR, "entriesComment", comment, {"contextRef": ctx})
    _sub(doc, NS_GL_COR, "periodCoveredStart", meta["period_start"], {"contextRef": ctx})
    _sub(doc, NS_GL_COR, "periodCoveredEnd", meta["period_end"], {"contextRef": ctx})
    _sub(doc, NS_GL_BUS, "sourceApplication", meta["source_application"], {"contextRef": ctx})
    if has_multicurrency:
        _sub(doc, NS_GL_MUC, "defaultCurrency", "iso4217:TRY", {"contextRef": ctx})


def _append_entry_detail(
    header_el: etree._Element,
    ctx: str,
    detail: dict[str, Any],
    *,
    include_entry_ref: bool = True,
) -> None:
    """Append a ``<gl-cor:entryDetail>`` following exact XBRL-GL 2006-10-25 sequence."""
    det = _sub(header_el, NS_GL_COR, "entryDetail")
    _sub(det, NS_GL_COR, "lineNumber", str(detail["line_number"]), {"contextRef": ctx})
    _sub(
        det,
        NS_GL_COR,
        "lineNumberCounter",
        str(detail["entry_counter"]),
        {"contextRef": ctx, "decimals": "INF", "unitRef": "countable"},
    )
    acc = _sub(det, NS_GL_COR, "account")
    _sub(acc, NS_GL_COR, "accountMainID", detail["account_main_id"], {"contextRef": ctx})
    _sub(acc, NS_GL_COR, "accountMainDescription", detail["account_main_name"], {"contextRef": ctx})
    if detail.get("account_sub_id"):
        sub_acc = _sub(acc, NS_GL_COR, "accountSub")
        _sub(
            sub_acc,
            NS_GL_COR,
            "accountSubDescription",
            detail["account_sub_name"],
            {"contextRef": ctx},
        )
        _sub(sub_acc, NS_GL_COR, "accountSubID", detail["account_sub_id"], {"contextRef": ctx})

    _sub(
        det,
        NS_GL_COR,
        "amount",
        fmt_amount(detail["amount"]),
        {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
    )

    if detail.get("orig_currency") and detail["orig_currency"] != "TRY":
        _sub(det, NS_GL_MUC, "amountCurrency", "iso4217:TRY", {"contextRef": ctx})
        _sub(
            det,
            NS_GL_MUC,
            "amountOriginalExchangeRateDate",
            detail["posting_date"],
            {"contextRef": ctx},
        )
        _sub(
            det,
            NS_GL_MUC,
            "amountOriginalAmount",
            fmt_amount(detail["orig_amount"]),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
        )
        _sub(
            det,
            NS_GL_MUC,
            "amountOriginalCurrency",
            f"iso4217:{detail['orig_currency']}",
            {"contextRef": ctx},
        )
        _sub(
            det,
            NS_GL_MUC,
            "amountOriginalExchangeRate",
            fmt_rate(detail["orig_rate"]),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
        )

    _sub(det, NS_GL_COR, "debitCreditCode", detail["dc"], {"contextRef": ctx})
    _sub(det, NS_GL_COR, "postingDate", detail["posting_date"], {"contextRef": ctx})

    if detail.get("doc_type"):
        _sub(det, NS_GL_COR, "documentType", detail["doc_type"], {"contextRef": ctx})
        if detail["doc_type"] == "other":
            _sub(
                det,
                NS_GL_COR,
                "documentTypeDescription",
                detail["doc_type_desc"],
                {"contextRef": ctx},
            )
        _sub(det, NS_GL_COR, "documentNumber", detail["doc_number"], {"contextRef": ctx})

    if include_entry_ref and detail.get("entry_number"):
        _sub(det, NS_GL_COR, "documentReference", detail["entry_number"], {"contextRef": ctx})

    if detail.get("doc_type") and detail.get("doc_date"):
        _sub(det, NS_GL_COR, "documentDate", detail["doc_date"], {"contextRef": ctx})

    if detail.get("payment_method"):
        _sub(det, NS_GL_BUS, "paymentMethod", detail["payment_method"], {"contextRef": ctx})

    if detail.get("comment"):
        _sub(det, NS_GL_COR, "detailComment", detail["comment"], {"contextRef": ctx})


def build_yevmiye_xml(
    meta: dict[str, Any],
    entries: list[dict[str, Any]],
) -> tuple[bytes, str]:
    """Build Yevmiye Defteri (`Y`) XML bytes and return ``(xml_bytes, sha256_b64)``."""
    ctx = "journal_context"
    root = etree.Element(
        qname(NS_EDEFTER, "defter"),
        {qname(NS_XSI, "schemaLocation"): "http://www.edefter.gov.tr ../xsd/edefter.xsd"},
        nsmap=NSMAP_ROOT,
    )
    xbrl, acc_entries = _build_xbrl_shell(root, ctx, meta)
    has_mc = any(
        ln.get("orig_currency") and ln["orig_currency"] != "TRY"
        for entry in entries
        for ln in entry["lines"]
    )
    uid = build_unique_id("YEV", meta["period_code"], meta["part_no"])
    comment = (
        f"{meta['period_start']} - {meta['period_end']} arası "
        f"{meta['company_name']} yevmiye defteri."
    )
    _build_document_info(
        acc_entries,
        ctx,
        meta,
        entries_type="journal",
        unique_id=uid,
        comment=comment,
        has_multicurrency=has_mc,
    )
    _build_entity_information(acc_entries, ctx, meta)

    for entry in entries:
        hdr = _sub(acc_entries, NS_GL_COR, "entryHeader")
        _sub(hdr, NS_GL_COR, "enteredBy", entry["entered_by"], {"contextRef": ctx})
        _sub(hdr, NS_GL_COR, "enteredDate", entry["entered_date"], {"contextRef": ctx})
        _sub(hdr, NS_GL_COR, "entryNumber", entry["entry_number"], {"contextRef": ctx})
        if entry.get("comment"):
            _sub(hdr, NS_GL_COR, "entryComment", entry["comment"], {"contextRef": ctx})
        _sub(
            hdr,
            NS_GL_BUS,
            "totalDebit",
            fmt_amount(entry["total_debit"]),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
        )
        _sub(
            hdr,
            NS_GL_BUS,
            "totalCredit",
            fmt_amount(entry["total_credit"]),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
        )
        _sub(
            hdr,
            NS_GL_COR,
            "entryNumberCounter",
            str(entry["entry_counter"]),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "countable"},
        )
        for line in entry["lines"]:
            _append_entry_detail(hdr, ctx, line, include_entry_ref=True)

    sha256_b64 = compute_xbrl_sha256_b64(xbrl)
    _sub(root, None, "HashValue", sha256_b64)
    return serialize_xml(root, "yevmiye.xslt"), sha256_b64


def build_kebir_xml(
    meta: dict[str, Any],
    entries: list[dict[str, Any]],
) -> tuple[bytes, str]:
    """Build Büyük Defter / Kebir (`K`) XML bytes and return ``(xml_bytes, sha256_b64)``."""
    ctx = "ledger_context"
    root = etree.Element(
        qname(NS_EDEFTER, "defter"),
        {qname(NS_XSI, "schemaLocation"): "http://www.edefter.gov.tr ../xsd/edefter.xsd"},
        nsmap=NSMAP_ROOT,
    )
    xbrl, acc_entries = _build_xbrl_shell(root, ctx, meta)

    # Group all lines by (account_main_id, account_sub_id) sorted lexicographically per Schematron
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    has_mc = False
    for entry in entries:
        for line in entry["lines"]:
            if line.get("orig_currency") and line["orig_currency"] != "TRY":
                has_mc = True
            key = (line["account_main_id"], line.get("account_sub_id") or "")
            grouped.setdefault(key, []).append(line)

    uid = build_unique_id("KEB", meta["period_code"], meta["part_no"])
    comment = (
        f"{meta['period_start']} - {meta['period_end']} arası "
        f"{meta['company_name']} büyük defteri."
    )
    _build_document_info(
        acc_entries,
        ctx,
        meta,
        entries_type="ledger",
        unique_id=uid,
        comment=comment,
        has_multicurrency=has_mc,
    )
    _build_entity_information(acc_entries, ctx, meta)

    for key in sorted(grouped.keys()):
        lines = sorted(
            grouped[key],
            key=lambda item: (item["entry_counter"], item["line_number"]),
        )
        sum_d = sum(
            (Decimal(str(ln["amount"])) for ln in lines if ln["dc"] == "D"),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        sum_c = sum(
            (Decimal(str(ln["amount"])) for ln in lines if ln["dc"] == "C"),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        # GİB Kebir Schematron rule (edefter_kebir.sch L173-176):
        # At least one of totalDebit/totalCredit must be 0, and
        # totalDebit - totalCredit == sum(D) - sum(C).
        diff = sum_d - sum_c
        if diff >= Decimal("0.00"):
            net_d, net_c = diff, Decimal("0.00")
        else:
            net_d, net_c = Decimal("0.00"), abs(diff)

        hdr = _sub(acc_entries, NS_GL_COR, "entryHeader")
        _sub(
            hdr,
            NS_GL_BUS,
            "totalDebit",
            fmt_amount(net_d),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
        )
        _sub(
            hdr,
            NS_GL_BUS,
            "totalCredit",
            fmt_amount(net_c),
            {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
        )
        for line in lines:
            _append_entry_detail(hdr, ctx, line, include_entry_ref=True)

    sha256_b64 = compute_xbrl_sha256_b64(xbrl)
    _sub(root, None, "HashValue", sha256_b64)
    return serialize_xml(root, "kebir.xslt"), sha256_b64


def compute_tax_detail_totals(entries: list[dict[str, Any]]) -> dict[str, tuple[Decimal, Decimal]]:
    """Compute period debit and credit movements for the 5 Berat tax accounts."""
    totals: dict[str, list[Decimal]] = {
        code: [Decimal("0.00"), Decimal("0.00")] for code, _ in BERAT_TAX_DETAIL_ACCOUNTS
    }
    for entry in entries:
        for line in entry["lines"]:
            main_id = line["account_main_id"]
            if main_id in totals:
                amt = Decimal(str(line["amount"])).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if line["dc"] == "D":
                    totals[main_id][0] += amt
                else:
                    totals[main_id][1] += amt
    return {code: (pair[0], pair[1]) for code, pair in totals.items()}


def build_berat_xml(
    meta: dict[str, Any],
    *,
    book_kind: str,
    ledger_bytes: bytes,
    ledger_sha256_b64: str,
    entry_count: int,
    tax_totals: dict[str, tuple[Decimal, Decimal]],
    include_tax_detail: bool = True,
    berat_uuid: str | None = None,
) -> bytes:
    """Build Yevmiye Beratı (`YB`) or Kebir Beratı (`KB`) pre-signing XML bytes."""
    if book_kind not in ("journal", "ledger"):
        raise ValueError(f"Unsupported Berat book_kind: {book_kind}")
    ctx = "journal_context" if book_kind == "journal" else "ledger_context"
    prefix = "YEV" if book_kind == "journal" else "KEB"
    label = "yevmiye defteri beratı" if book_kind == "journal" else "büyük defter beratı"

    root = etree.Element(
        qname(NS_EDEFTER, "berat"),
        {qname(NS_XSI, "schemaLocation"): "http://www.edefter.gov.tr ../xsd/edefter.xsd"},
        nsmap=NSMAP_ROOT,
    )
    _xbrl, acc_entries = _build_xbrl_shell(
        root,
        ctx,
        meta,
        segment_uuid=berat_uuid or str(uuid.uuid4()),
        segment_entry_count=entry_count if book_kind == "journal" else None,
        segment_size_mb=fmt_mb(len(ledger_bytes)),
        vergi_detaysiz=not include_tax_detail,
    )
    uid = build_unique_id(prefix, meta["period_code"], meta["part_no"])
    comment = f"{meta['period_start']} - {meta['period_end']} arası {meta['company_name']} {label}."
    _build_document_info(
        acc_entries,
        ctx,
        meta,
        entries_type=book_kind,
        unique_id=uid,
        comment=comment,
    )
    _build_entity_information(acc_entries, ctx, meta)

    if include_tax_detail:
        hdr = _sub(acc_entries, NS_GL_COR, "entryHeader")
        _sub(hdr, NS_GL_COR, "qualifierEntry", "standard", {"contextRef": ctx})
        line_no = 1
        for main_code, main_desc in BERAT_TAX_DETAIL_ACCOUNTS:
            debit_amt, credit_amt = tax_totals.get(main_code, (Decimal("0.00"), Decimal("0.00")))
            for dc, amt in (("D", debit_amt), ("C", credit_amt)):
                det = _sub(hdr, NS_GL_COR, "entryDetail")
                _sub(det, NS_GL_COR, "lineNumber", str(line_no), {"contextRef": ctx})
                acc = _sub(det, NS_GL_COR, "account")
                _sub(acc, NS_GL_COR, "accountMainID", main_code, {"contextRef": ctx})
                _sub(acc, NS_GL_COR, "accountMainDescription", main_desc, {"contextRef": ctx})
                _sub(
                    det,
                    NS_GL_COR,
                    "amount",
                    fmt_amount(amt),
                    {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
                )
                _sub(det, NS_GL_COR, "debitCreditCode", dc, {"contextRef": ctx})
                xinfo = _sub(det, NS_GL_COR, "xbrlInfo")
                _sub(xinfo, NS_GL_COR, "xbrlInclude", "period_change", {"contextRef": ctx})
                line_no += 1

    _sub(root, None, "HashValue", ledger_sha256_b64)
    return serialize_xml(root, "berat.xslt")


def compute_main_account_summary(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate debit/credit amounts and line counts per main account for Defter Raporu."""
    summary: dict[str, dict[str, Any]] = {}
    for entry in entries:
        for line in entry["lines"]:
            main_id = line["account_main_id"]
            row = summary.setdefault(
                main_id,
                {
                    "main_id": main_id,
                    "main_name": line["account_main_name"],
                    "debit_total": Decimal("0.00"),
                    "debit_count": 0,
                    "credit_total": Decimal("0.00"),
                    "credit_count": 0,
                },
            )
            amt = Decimal(str(line["amount"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if line["dc"] == "D":
                row["debit_total"] += amt
                row["debit_count"] += 1
            else:
                row["credit_total"] += amt
                row["credit_count"] += 1
    return [summary[code] for code in sorted(summary.keys())]


def build_defter_raporu_xml(
    meta: dict[str, Any],
    main_summary: list[dict[str, Any]],
    *,
    report_uuid: str | None = None,
) -> bytes:
    """Build Defter Raporu Beratı (`DR`) pre-signing XML bytes."""
    ctx = "now"
    root = etree.Element(
        qname(NS_EDEFTER, "defterraporu"),
        {qname(NS_XSI, "schemaLocation"): "http://www.edefter.gov.tr ../xsd/edefter.xsd"},
        nsmap=NSMAP_ROOT,
    )
    _xbrl, acc_entries = _build_xbrl_shell(
        root,
        ctx,
        meta,
        segment_uuid=report_uuid or str(uuid.uuid4()),
    )
    uid = build_unique_id("EDR", meta["period_code"], meta["part_no"])
    comment = (
        f"{meta['period_start']} - {meta['period_end']} arası "
        f"{meta['company_name']} Berat (Defter Raporu)."
    )
    _build_document_info(
        acc_entries,
        ctx,
        meta,
        entries_type="trialbalance",
        unique_id=uid,
        comment=comment,
    )
    _build_entity_information(acc_entries, ctx, meta)

    hdr = _sub(acc_entries, NS_GL_COR, "entryHeader")
    _sub(hdr, NS_GL_COR, "qualifierEntry", "standard", {"contextRef": ctx})
    line_no = 1
    for item in main_summary:
        for dc, amt, cnt in (
            ("D", item["debit_total"], item["debit_count"]),
            ("C", item["credit_total"], item["credit_count"]),
        ):
            det = _sub(hdr, NS_GL_COR, "entryDetail")
            _sub(det, NS_GL_COR, "lineNumber", str(line_no), {"contextRef": ctx})
            acc = _sub(det, NS_GL_COR, "account")
            _sub(acc, NS_GL_COR, "accountMainID", item["main_id"], {"contextRef": ctx})
            _sub(acc, NS_GL_COR, "accountMainDescription", item["main_name"], {"contextRef": ctx})
            _sub(
                det,
                NS_GL_COR,
                "amount",
                fmt_amount(amt),
                {"contextRef": ctx, "decimals": "INF", "unitRef": "try"},
            )
            _sub(det, NS_GL_COR, "debitCreditCode", dc, {"contextRef": ctx})
            _sub(det, NS_GL_COR, "documentApplyToNumber", str(cnt), {"contextRef": ctx})
            xinfo = _sub(det, NS_GL_COR, "xbrlInfo")
            _sub(xinfo, NS_GL_COR, "xbrlInclude", "period_change", {"contextRef": ctx})
            line_no += 1

    return serialize_xml(root, "defterraporu.xslt")


class _OfflineEdefterResolver(etree.Resolver):
    """Resolve all XBRL / XAdES / XMLDSig schemaLocation references strictly offline."""

    def resolve(self, url, pubid, context):
        name = Path(url).name
        direct = XSD_DIR / name
        if direct.is_file():
            return self.resolve_filename(str(direct), context)
        for candidate in XSD_DIR.rglob(name):
            return self.resolve_filename(str(candidate), context)
        return None


@lru_cache(maxsize=1)
def _load_edefter_schema() -> etree.XMLSchema:
    parser = etree.XMLParser(no_network=True)
    parser.resolvers.add(_OfflineEdefterResolver())
    doc = etree.parse(str(XSD_DIR / "edefter.xsd"), parser)
    return etree.XMLSchema(doc)


def _dummy_ds_signature() -> etree._Element:
    """Construct a schema-valid empty `<ds:Signature>` envelope for unsigned XSD checking."""
    sig = etree.Element(qname(NS_DS, "Signature"), nsmap={"ds": NS_DS})
    signed_info = _sub(sig, NS_DS, "SignedInfo")
    _sub(
        signed_info,
        NS_DS,
        "CanonicalizationMethod",
        attrib={"Algorithm": "http://www.w3.org/TR/2001/REC-xml-c14n-20010315#WithComments"},
    )
    _sub(
        signed_info,
        NS_DS,
        "SignatureMethod",
        attrib={"Algorithm": "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"},
    )
    ref = _sub(signed_info, NS_DS, "Reference", attrib={"URI": ""})
    _sub(
        ref,
        NS_DS,
        "DigestMethod",
        attrib={"Algorithm": "http://www.w3.org/2001/04/xmlenc#sha256"},
    )
    _sub(ref, NS_DS, "DigestValue", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
    _sub(sig, NS_DS, "SignatureValue", "AAAA")
    return sig


def validate_edefter_xml(xml_bytes: bytes, *, allow_unsigned: bool = True) -> list[str]:
    """Validate an e-Defter XML payload offline against GİB's official ``edefter.xsd``.

    For unsigned pre-signing ``<edefter:berat>`` and ``<edefter:defterraporu>`` files
    (where Mali Mühür / e-İmza will append ``<ds:Signature>`` externally), setting
    ``allow_unsigned=True`` validates the full XBRL-GL document by appending a temporary
    in-memory ``<ds:Signature>`` envelope solely during schema validation.
    """
    schema = _load_edefter_schema()
    parser = etree.XMLParser(no_network=True)
    try:
        root = etree.fromstring(xml_bytes, parser)
    except etree.XMLSyntaxError as exc:
        return [f"XML syntax error: {exc}"]

    local = etree.QName(root).localname
    if allow_unsigned and local in ("berat", "defterraporu"):
        if root.find(qname(NS_DS, "Signature")) is None:
            root.append(_dummy_ds_signature())

    if schema.validate(root):
        return []
    return [f"Line {err.line}: {err.message}" for err in schema.error_log]


def check_edefter_schematron(
    xml_bytes: bytes,
    doc_code: str,
    filename: str,
) -> list[str]:
    """Evaluate all non-signature GİB Schematron business rules for Y, K, YB, KB, and DR."""
    errors: list[str] = []
    try:
        root = etree.fromstring(xml_bytes, etree.XMLParser(no_network=True))
    except etree.XMLSyntaxError as exc:
        return [f"XML parse error: {exc}"]

    def xp(node, expr):
        return node.xpath(expr, namespaces=NSMAP_XPATH)

    def xtext(node, expr) -> str:
        res = xp(node, expr)
        if not res:
            return ""
        val = res[0]
        return (val.text or "").strip() if isinstance(val, etree._Element) else str(val).strip()

    expected_root = {
        "Y": "defter",
        "K": "defter",
        "YB": "berat",
        "KB": "berat",
        "DR": "defterraporu",
    }[doc_code]
    if etree.QName(root).localname != expected_root:
        errors.append(f"Root element must be edefter:{expected_root}.")

    # Every @decimals attribute must equal 'INF'
    for bad in xp(root, "//*[@decimals and @decimals != 'INF']"):
        errors.append(f"Invalid @decimals={bad.get('decimals')!r} on {bad.tag}; must be 'INF'.")

    xbrl_nodes = xp(root, "xbrli:xbrl")
    if len(xbrl_nodes) != 1:
        return [*errors, "Exactly one xbrli:xbrl element is required."]
    xbrl = xbrl_nodes[0]

    vkn = xtext(xbrl, "xbrli:context/xbrli:entity/xbrli:identifier")
    if not VKN_TCKN_RE.match(vkn):
        errors.append(f"xbrli:identifier must be 10 or 11 digits, got {vkn!r}.")
    if vkn and f"{vkn}-" not in filename:
        errors.append(f"Filename {filename!r} must include VKN/TCKN {vkn!r}.")

    doc_info_nodes = xp(xbrl, "gl-cor:accountingEntries/gl-cor:documentInfo")
    if len(doc_info_nodes) != 1:
        return [*errors, "gl-cor:documentInfo is required."]
    doc_info = doc_info_nodes[0]

    entries_type = xtext(doc_info, "gl-cor:entriesType")
    expected_type = {
        "Y": "journal",
        "K": "ledger",
        "YB": "journal",
        "KB": "ledger",
        "DR": "trialbalance",
    }[doc_code]
    if entries_type != expected_type:
        errors.append(f"entriesType must be {expected_type!r}, got {entries_type!r}.")

    uid = xtext(doc_info, "gl-cor:uniqueID")
    expected_prefix = {"Y": "YEV", "K": "KEB", "YB": "YEV", "KB": "KEB", "DR": "EDR"}[doc_code]
    if len(uid) != 15 or not uid.startswith(expected_prefix):
        errors.append(
            f"uniqueID must be 15 chars starting with {expected_prefix!r}, got {uid!r}."
        )

    p_start = xtext(doc_info, "gl-cor:periodCoveredStart")
    p_end = xtext(doc_info, "gl-cor:periodCoveredEnd")
    c_date = xtext(doc_info, "gl-cor:creationDate")
    if not (p_start and p_end and c_date):
        errors.append("periodCoveredStart, periodCoveredEnd, and creationDate are required.")
    else:
        if p_end < p_start:
            errors.append("periodCoveredEnd must be >= periodCoveredStart.")
        if c_date < p_end:
            errors.append("creationDate must be >= periodCoveredEnd.")
        if p_start[:7] != p_end[:7]:
            errors.append("periodCoveredStart and periodCoveredEnd must be in the same month.")
        period_yyyymm = p_start[:4] + p_start[5:7]
        if f"-{period_yyyymm}-" not in filename:
            errors.append(f"Filename {filename!r} must contain period -{period_yyyymm}-.")
        if period_yyyymm not in uid:
            errors.append(f"uniqueID {uid!r} must contain period {period_yyyymm}.")

    if not xtext(doc_info, "gl-bus:sourceApplication"):
        errors.append("gl-bus:sourceApplication is required.")

    # Entity information checks
    ent_nodes = xp(xbrl, "gl-cor:accountingEntries/gl-cor:entityInformation")
    if len(ent_nodes) != 1:
        return [*errors, "gl-cor:entityInformation is required."]
    ent = ent_nodes[0]
    if not xtext(ent, "gl-bus:entityPhoneNumber/gl-bus:phoneNumber"):
        errors.append("entityPhoneNumber/phoneNumber is required.")
    if not xtext(ent, "gl-bus:entityEmailAddressStructure/gl-bus:entityEmailAddress"):
        errors.append("entityEmailAddress is required.")
    if not xtext(ent, "gl-bus:entityWebSite/gl-bus:webSiteURL"):
        errors.append("entityWebSite/webSiteURL is required.")
    if not xtext(ent, "gl-bus:businessDescription"):
        errors.append("businessDescription (NACE code) is required.")
    fy_start = xtext(ent, "gl-bus:fiscalYearStart")
    fy_end = xtext(ent, "gl-bus:fiscalYearEnd")
    if not (fy_start and fy_end and fy_end > fy_start):
        errors.append("fiscalYearEnd must be > fiscalYearStart.")
    expected_org_desc = "Adı Soyadı" if len(vkn) == 11 else "Kurum Unvanı"
    title_nodes = xp(
        ent,
        f"gl-bus:organizationIdentifiers[gl-bus:organizationDescription='{expected_org_desc}']",
    )
    if len(title_nodes) != 1 or len(xtext(title_nodes[0], "gl-bus:organizationIdentifier")) < 2:
        errors.append(f"Exactly one organizationIdentifiers with {expected_org_desc!r} >= 2 chars.")
    for req_addr in (
        "organizationBuildingNumber",
        "organizationAddressStreet",
        "organizationAddressCity",
        "organizationAddressZipOrPostalCode",
        "organizationAddressCountry",
    ):
        if not xtext(ent, f"gl-bus:organizationAddress/gl-bus:{req_addr}"):
            errors.append(f"organizationAddress/{req_addr} is required.")
    acc_infos = xp(ent, "gl-bus:accountantInformation")
    if not acc_infos:
        errors.append("At least one accountantInformation block is required.")
    for acc_info in acc_infos:
        if not xtext(acc_info, "gl-bus:accountantName"):
            errors.append("accountantName is required.")
        if not xtext(acc_info, "gl-bus:accountantEngagementTypeDescription"):
            errors.append("accountantEngagementTypeDescription is required.")

    headers = xp(xbrl, "gl-cor:accountingEntries/gl-cor:entryHeader")

    if doc_code == "Y":
        if "-Y-000000" in filename and not headers:
            errors.append("Full-month Yevmiye (-Y-000000) must have at least 1 entryHeader.")
        prev_counter = None
        prev_date = None
        prev_line_no = None
        for hdr in headers:
            if len(xtext(hdr, "gl-cor:enteredBy")) < 2:
                errors.append("enteredBy must be at least 2 characters.")
            e_date = xtext(hdr, "gl-cor:enteredDate")
            if p_start and p_end and not (p_start <= e_date <= p_end):
                errors.append(f"enteredDate {e_date} outside [{p_start}, {p_end}].")
            if prev_date and e_date < prev_date:
                errors.append(
                    f"Yevmiye entries not chronologically sorted ({e_date} < {prev_date})."
                )
            prev_date = e_date
            counter = int(xtext(hdr, "gl-cor:entryNumberCounter") or 0)
            if prev_counter is not None and counter != prev_counter + 1:
                errors.append(f"entryNumberCounter not gapless ({prev_counter} -> {counter}).")
            prev_counter = counter
            td_str = xtext(hdr, "gl-bus:totalDebit")
            tc_str = xtext(hdr, "gl-bus:totalCredit")
            if not AMOUNT_2DP_RE.match(td_str) or not AMOUNT_2DP_RE.match(tc_str):
                errors.append(f"Entry {counter}: totalDebit/totalCredit exceeds 2 decimals.")
            td, tc = Decimal(td_str or "0"), Decimal(tc_str or "0")
            if td != tc:
                errors.append(f"Entry {counter}: totalDebit ({td}) != totalCredit ({tc}).")
            details = xp(hdr, "gl-cor:entryDetail")
            if len(details) < 2:
                errors.append(f"Entry {counter}: must have at least 2 entryDetail lines.")
            sum_d, sum_c = Decimal("0"), Decimal("0")
            entry_num = xtext(hdr, "gl-cor:entryNumber")
            for det in details:
                ln_no = int(xtext(det, "gl-cor:lineNumber") or 0)
                if prev_line_no is not None and ln_no != prev_line_no + 1:
                    errors.append(f"lineNumber not gapless ({prev_line_no} -> {ln_no}).")
                prev_line_no = ln_no
                if int(xtext(det, "gl-cor:lineNumberCounter") or 0) != counter:
                    errors.append(f"Line {ln_no}: lineNumberCounter != entryNumberCounter.")
                if xtext(det, "gl-cor:postingDate") != e_date:
                    errors.append(f"Line {ln_no}: postingDate != enteredDate.")
                doc_ref = xtext(det, "gl-cor:documentReference")
                if doc_ref and entry_num and doc_ref != entry_num:
                    errors.append(f"Line {ln_no}: documentReference != entryNumber.")
                _check_detail_common(det, xtext, errors)
                amt = Decimal(xtext(det, "gl-cor:amount") or "0")
                if xtext(det, "gl-cor:debitCreditCode") == "D":
                    sum_d += amt
                else:
                    sum_c += amt
            if sum_d != td or sum_c != tc:
                errors.append(
                    f"Entry {counter}: detail sums (D={sum_d}, C={sum_c}) != totals ({td}, {tc})."
                )

    elif doc_code == "K":
        main_ids: list[str] = []
        seen_no_sub: set[str] = set()
        seen_sub: set[str] = set()
        for hdr in headers:
            details = xp(hdr, "gl-cor:entryDetail")
            if not details:
                errors.append("Kebir entryHeader must have at least 1 entryDetail.")
                continue
            td_str = xtext(hdr, "gl-bus:totalDebit")
            tc_str = xtext(hdr, "gl-bus:totalCredit")
            td, tc = Decimal(td_str or "0"), Decimal(tc_str or "0")
            if td != Decimal("0") and tc != Decimal("0"):
                errors.append(f"Kebir header must have totalDebit=0 or totalCredit=0 ({td}, {tc}).")
            hdr_mains: set[str] = set()
            hdr_subs: set[str] = set()
            sum_d, sum_c = Decimal("0"), Decimal("0")
            prev_lnc = 0
            for det in details:
                lnc = int(xtext(det, "gl-cor:lineNumberCounter") or 0)
                if lnc < prev_lnc:
                    errors.append(f"Kebir lineNumberCounter not monotonic ({lnc} < {prev_lnc}).")
                prev_lnc = lnc
                p_date = xtext(det, "gl-cor:postingDate")
                if p_start and p_end and not (p_start <= p_date <= p_end):
                    errors.append(f"Kebir postingDate {p_date} outside period.")
                _check_detail_common(det, xtext, errors)
                mid = xtext(det, "gl-cor:account/gl-cor:accountMainID")
                sid = xtext(det, "gl-cor:account/gl-cor:accountSub/gl-cor:accountSubID")
                hdr_mains.add(mid)
                if sid:
                    hdr_subs.add(sid)
                amt = Decimal(xtext(det, "gl-cor:amount") or "0")
                if xtext(det, "gl-cor:debitCreditCode") == "D":
                    sum_d += amt
                else:
                    sum_c += amt
            if td - tc != sum_d - sum_c:
                errors.append(
                    f"Kebir net balance mismatch: {td}-{tc} != {sum_d}-{sum_c}."
                )
            if len(hdr_mains) != 1:
                errors.append("Kebir entryHeader must contain exactly one accountMainID.")
            if len(hdr_subs) > 1:
                errors.append("Kebir entryHeader must contain at most one accountSubID.")
            first_main = next(iter(hdr_mains))
            main_ids.append(first_main)
            if hdr_subs:
                sub_id = next(iter(hdr_subs))
                if sub_id in seen_sub:
                    errors.append(f"Duplicate Kebir accountSubID header: {sub_id}.")
                seen_sub.add(sub_id)
            else:
                if first_main in seen_no_sub:
                    errors.append(f"Duplicate Kebir main-only header: {first_main}.")
                seen_no_sub.add(first_main)
        if main_ids != sorted(main_ids):
            errors.append("Kebir entryHeaders are not sorted by accountMainID.")

    elif doc_code in ("YB", "KB"):
        seg_uuid = xtext(xbrl, "xbrli:context/xbrli:entity/xbrli:segment/gl-cor:uniqueID")
        if not UUID_RE.match(seg_uuid):
            errors.append(f"Berat segment uniqueID must be a UUID, got {seg_uuid!r}.")
        seg_mb = xtext(xbrl, "xbrli:context/xbrli:entity/xbrli:segment/gl-bus:measurableQuantity")
        if not AMOUNT_2DP_RE.match(seg_mb):
            errors.append(f"Berat measurableQuantity must have max 2 decimals, got {seg_mb!r}.")
        has_num_entries = bool(
            xp(xbrl, "xbrli:context/xbrli:entity/xbrli:segment/gl-bus:numberOfEntries")
        )
        if doc_code == "YB" and not has_num_entries:
            errors.append("Yevmiye Berat must contain segment/gl-bus:numberOfEntries.")
        if doc_code == "KB" and has_num_entries:
            errors.append("Kebir Berat must NOT contain segment/gl-bus:numberOfEntries.")
        vergi_detaysiz = (
            xtext(xbrl, "xbrli:context/xbrli:entity/xbrli:segment/gl-cor:identifierAuthorityCode")
            == "VERGI_DETAYSIZ"
        )
        if vergi_detaysiz:
            if headers:
                errors.append("VERGI_DETAYSIZ Berat must have 0 entryHeader elements.")
        else:
            if len(headers) != 1:
                errors.append("Standard Berat must have exactly 1 tax-detail entryHeader.")
            else:
                hdr = headers[0]
                if xtext(hdr, "gl-cor:qualifierEntry") != "standard":
                    errors.append("Berat qualifierEntry must be 'standard'.")
                details = xp(hdr, "gl-cor:entryDetail")
                if len(details) != 10:
                    errors.append(f"Berat tax detail must have 10 lines, got {len(details)}.")
                seen_pairs = set()
                for idx, det in enumerate(details, start=1):
                    if int(xtext(det, "gl-cor:lineNumber") or 0) != idx:
                        errors.append(f"Berat tax detail lineNumber expected {idx}.")
                    mid = xtext(det, "gl-cor:account/gl-cor:accountMainID")
                    dc = xtext(det, "gl-cor:debitCreditCode")
                    seen_pairs.add((mid, dc))
                    if xtext(det, "gl-cor:xbrlInfo/gl-cor:xbrlInclude") != "period_change":
                        errors.append("Berat xbrlInclude must be 'period_change'.")
                    amt_str = xtext(det, "gl-cor:amount")
                    if not AMOUNT_2DP_RE.match(amt_str):
                        errors.append(f"Berat amount {amt_str!r} exceeds 2 decimals.")
                expected_pairs = {
                    (code, dc)
                    for code, _ in BERAT_TAX_DETAIL_ACCOUNTS
                    for dc in ("D", "C")
                }
                if seen_pairs != expected_pairs:
                    errors.append(
                        "Berat tax detail missing required 391/191/600/601/602 D/C pairs."
                    )

    elif doc_code == "DR":
        seg_uuid = xtext(xbrl, "xbrli:context/xbrli:entity/xbrli:segment/gl-cor:uniqueID")
        if not UUID_RE.match(seg_uuid):
            errors.append(f"Defter Raporu segment uniqueID must be UUID, got {seg_uuid!r}.")
        if len(headers) != 1:
            errors.append("Defter Raporu must have exactly 1 entryHeader.")
        else:
            hdr = headers[0]
            if xtext(hdr, "gl-cor:qualifierEntry") != "standard":
                errors.append("Defter Raporu qualifierEntry must be 'standard'.")
            details = xp(hdr, "gl-cor:entryDetail")
            seen_d: set[str] = set()
            seen_c: set[str] = set()
            for idx, det in enumerate(details, start=1):
                if int(xtext(det, "gl-cor:lineNumber") or 0) != idx:
                    errors.append(f"Defter Raporu lineNumber expected {idx}.")
                mid = xtext(det, "gl-cor:account/gl-cor:accountMainID")
                dc = xtext(det, "gl-cor:debitCreditCode")
                cnt = xtext(det, "gl-cor:documentApplyToNumber")
                if not cnt.isdigit():
                    errors.append(f"Defter Raporu documentApplyToNumber must be integer: {cnt!r}.")
                if xtext(det, "gl-cor:xbrlInfo/gl-cor:xbrlInclude") != "period_change":
                    errors.append("Defter Raporu xbrlInclude must be 'period_change'.")
                amt_str = xtext(det, "gl-cor:amount")
                if not AMOUNT_2DP_RE.match(amt_str):
                    errors.append(f"Defter Raporu amount {amt_str!r} exceeds 2 decimals.")
                if dc == "D":
                    seen_d.add(mid)
                elif dc == "C":
                    seen_c.add(mid)
            if seen_d != seen_c:
                errors.append("Defter Raporu must have both D and C rows for every main account.")

    return errors


def _check_detail_common(det: etree._Element, xtext, errors: list[str]) -> None:
    """Common Yevmiye/Kebir entryDetail Schematron assertions."""
    mid = xtext(det, "gl-cor:account/gl-cor:accountMainID")
    if len(mid) not in (3, 4):
        errors.append(f"accountMainID must be 3 or 4 chars, got {mid!r}.")
    if not xtext(det, "gl-cor:account/gl-cor:accountMainDescription"):
        errors.append("accountMainDescription is required.")
    sid = xtext(det, "gl-cor:account/gl-cor:accountSub/gl-cor:accountSubID")
    if sid and not sid.startswith(mid):
        errors.append(f"accountSubID {sid!r} must start with accountMainID {mid!r}.")
    amt_str = xtext(det, "gl-cor:amount")
    if not AMOUNT_2DP_RE.match(amt_str) or Decimal(amt_str) <= Decimal("0"):
        errors.append(f"entryDetail amount must be > 0 with max 2 decimals, got {amt_str!r}.")
    doc_type = xtext(det, "gl-cor:documentType")
    doc_num = xtext(det, "gl-cor:documentNumber")
    doc_date = xtext(det, "gl-cor:documentDate")
    if doc_type in ("invoice", "check", "other") and not (doc_num and doc_date):
        errors.append(f"documentType={doc_type!r} requires documentNumber and documentDate.")
    if doc_type == "other" and not xtext(det, "gl-cor:documentTypeDescription"):
        errors.append("documentType='other' requires documentTypeDescription.")
    if (doc_num or doc_date) and not doc_type:
        errors.append("documentNumber/documentDate require documentType.")
