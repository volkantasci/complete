# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""GİB e-Beyanname BDP XML builders and offline XSD validator (v134.0)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from lxml import etree

XSD_DIR = Path(__file__).resolve().parent.parent / "data" / "xsd"

SCHEMA_META = {
    "kdv1": ("KDV1_45", "KDV1_45.xsd"),
    "kdv2": ("KDV2_16", "KDV2_16.xsd"),
    "muhsgk": ("MUHSGK_22", "MUHSGK_22.xsd"),
    "damga": ("DAMGA_5", "DAMGA_5.xsd"),
}

_SCHEMA_CACHE: dict[str, etree.XMLSchema] = {}


def fmt_amount(value: float | Decimal) -> str:
    """Format a monetary amount with exactly 2 decimal places (GİB tutar_type)."""
    dec = Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if dec == Decimal("-0.00"):
        dec = Decimal("0.00")
    return f"{dec:.2f}"


def fmt_int_rate(value: float | int) -> str:
    """Format an integer percentage rate 0..99 (GİB oran_type)."""
    return str(max(0, min(99, round(float(value or 0)))))


def _latin5(text: str | None) -> str:
    """Keep all ISO-8859-9 (Turkish) characters and replace unsupported Unicode safely."""
    raw = str(text or "")
    for bad, repl in (("\u2014", "-"), ("\u2013", "-"), ("\u2019", "'"), ("\u2018", "'")):
        raw = raw.replace(bad, repl)
    return raw.encode("iso-8859-9", errors="replace").decode("iso-8859-9")


def _el(parent: etree._Element, tag: str, text: str | None = None, **attrib: str) -> etree._Element:
    node = etree.SubElement(parent, tag, **attrib)
    if text is not None:
        node.text = _latin5(text)
    return node


def _append_identity(parent: etree._Element, tag: str, ident: dict[str, str], **attrib: str):
    node = _el(parent, tag, **attrib)
    if ident.get("vergiNo"):
        _el(node, "vergiNo", ident["vergiNo"])
    _el(node, "soyadi", ident["soyadi"])
    if ident.get("adi"):
        _el(node, "adi", ident["adi"])
    if ident.get("tcKimlikNo"):
        _el(node, "tcKimlikNo", ident["tcKimlikNo"])
    if ident.get("ticSicilNo"):
        _el(node, "ticSicilNo", ident["ticSicilNo"])
    if ident.get("eposta"):
        _el(node, "eposta", ident["eposta"])
    _el(node, "alanKodu", ident["alanKodu"])
    _el(node, "telNo", ident["telNo"])
    return node


def _build_genel(root: etree._Element, header: dict) -> etree._Element:
    genel = _el(root, "genel")
    idari = _el(genel, "idari")
    _el(idari, "vdKodu", header["vd_kodu"])
    donem = _el(idari, "donem")
    _el(donem, "tip", header["period_type"])
    _el(donem, "yil", str(header["year"]))
    _el(donem, "ay", str(header["month"]))
    _append_identity(genel, "mukellef", header["mukellef"])
    _append_identity(genel, "hsv", header["hsv"], sifat=header["hsv_sifat"])
    if header.get("duzenleyen"):
        _append_identity(genel, "duzenleyen", header["duzenleyen"])
    if header.get("gonderen"):
        _append_identity(genel, "gonderen", header["gonderen"])
    return genel


def build_kdv1_xml(header: dict, payload: dict) -> bytes:
    """Build a GİB KDV1_45 ISO-8859-9 XML document."""
    root = etree.Element("beyanname", kodVer="KDV1_45", paraBirimi="TL")
    _build_genel(root, header)
    ozel = _el(root, "ozel")

    std_lines = payload.get("standard_lines", [])
    if std_lines:
        parent = _el(ozel, "tevkifatUygulanmayanlar")
        vergi_top = Decimal("0.00")
        for row in std_lines:
            item = _el(parent, "tevkifatUygulanmayan")
            _el(item, "tevkifatUygulanmayanIslemTuru", row["code"] or "1100")
            _el(item, "matrah", fmt_amount(row["base"]))
            _el(item, "oran", fmt_int_rate(row["rate"]))
            _el(item, "vergi", fmt_amount(row["tax"]))
            vergi_top += Decimal(fmt_amount(row["tax"]))
        _el(ozel, "vergiToplami", fmt_amount(vergi_top))

    wh_lines = payload.get("partial_wh_lines", [])
    if wh_lines:
        parent = _el(ozel, "kismiTevkifatUygulananlar")
        kismi_top = Decimal("0.00")
        for row in wh_lines:
            item = _el(parent, "kismiTevkifatUygulanan")
            _el(item, "kismiTevkifatUygulananIslemTuru", row["code"] or "604")
            _el(item, "matrah", fmt_amount(row["base"]))
            _el(item, "oran", fmt_int_rate(row["rate"]))
            _el(item, "tevkifatOrani", row["wh_rate"] or "5/10")
            _el(item, "vergi", fmt_amount(row["tax"]))
            kismi_top += Decimal(fmt_amount(row["tax"]))
        _el(ozel, "kismiVergiToplami", fmt_amount(kismi_top))

    _el(ozel, "toplamMatrah", fmt_amount(payload["total_base"]))
    _el(ozel, "hesaplananKDV", fmt_amount(payload["calculated_vat"]))
    if Decimal(fmt_amount(payload.get("additional_vat", 0))) > 0:
        _el(ozel, "ilaveEdilecekKDV", fmt_amount(payload["additional_vat"]))
    _el(ozel, "toplamKDV", fmt_amount(payload["total_vat"]))

    ded_lines = payload.get("deduction_lines", [])
    if ded_lines:
        parent = _el(ozel, "indirimler")
        ded_top = Decimal("0.00")
        for row in ded_lines:
            item = _el(parent, "indirim")
            _el(item, "indirimTuru", row["code"])
            _el(item, "vergi", fmt_amount(row["tax"]))
            ded_top += Decimal(fmt_amount(row["tax"]))
        _el(ozel, "indirimlerToplami", fmt_amount(ded_top))

    ded_od_lines = payload.get("deduction_od_lines", [])
    if ded_od_lines:
        parent = _el(ozel, "indirilecekKDVODler")
        od_top = Decimal("0.00")
        for row in ded_od_lines:
            item = _el(parent, "indirilecekKDVOD")
            _el(item, "indirimTuru", row["code"] or "108")
            _el(item, "oran", fmt_int_rate(row["rate"]))
            _el(item, "bedel", fmt_amount(row["base"]))
            _el(item, "KDVTutari", fmt_amount(row["tax"]))
            od_top += Decimal(fmt_amount(row["tax"]))
        _el(ozel, "indirilecekKDVODToplamKDV", fmt_amount(od_top))

    exempt_lines = payload.get("exempt_lines", [])
    if exempt_lines:
        parent = _el(ozel, "tamIstisnalar")
        ex_base = Decimal("0.00")
        ex_yuk = Decimal("0.00")
        for row in exempt_lines:
            item = _el(parent, "tamIstisna")
            _el(item, "islemTuru", row["code"] or "301")
            _el(item, "teslimVeHizmetTutari", fmt_amount(row["base"]))
            _el(item, "yuklenilenKDV", fmt_amount(row.get("tax", 0)))
            ex_base += Decimal(fmt_amount(row["base"]))
            ex_yuk += Decimal(fmt_amount(row.get("tax", 0)))
        _el(ozel, "toplamTamTeslimVeHizmetTutari", fmt_amount(ex_base))
        _el(ozel, "toplamTamYuklenilenKDV", fmt_amount(ex_yuk))
        _el(ozel, "istisnaKapsamiTeslimVeHizmet", fmt_amount(ex_base))

    payable = Decimal(fmt_amount(payload.get("payable_vat", 0)))
    if payable > 0:
        _el(ozel, "odenmesiGerekenKDV", fmt_amount(payable))
        _el(ozel, "buDonemdeOdenmesiGerekenKDV", fmt_amount(payable))

    _el(ozel, "sonrakiDonemeDevredenKDV", fmt_amount(payload.get("carried_forward_vat", 0)))
    _el(
        ozel,
        "teslimVeHizmetleriTeskilEdenBedelAylik",
        fmt_amount(payload.get("monthly_deliveries", 0)),
    )
    _el(
        ozel,
        "teslimVeHizmetleriTeskilEdenBedelKumulatif",
        fmt_amount(payload.get("cumulative_deliveries", 0)),
    )
    _el(ozel, "krediKarti", fmt_amount(payload.get("credit_card_sales", 0)))

    return etree.tostring(root, xml_declaration=True, encoding="ISO-8859-9", pretty_print=True)


def build_kdv2_xml(header: dict, payload: dict) -> bytes:
    """Build a GİB KDV2_16 ISO-8859-9 XML document."""
    root = etree.Element("beyanname", kodVer="KDV2_16", paraBirimi="TL")
    _build_genel(root, header)

    full_lines = payload.get("full_wh_lines", [])
    partial_lines = payload.get("partial_wh_lines", [])
    vendor_lines = payload.get("vendor_lines", [])
    if payload.get("has_no_declaration") or (not full_lines and not partial_lines):
        _el(root, "beyanimYok")
        return etree.tostring(root, xml_declaration=True, encoding="ISO-8859-9", pretty_print=True)

    ozel = _el(root, "ozel")
    if full_lines:
        parent = _el(ozel, "tevkifatUygulanmayanlar")
        for row in full_lines:
            item = _el(parent, "tevkifatUygulanmayan")
            _el(item, "islemTuru", row["code"] or "150")
            _el(item, "matrah", fmt_amount(row["base"]))
            _el(item, "oran", fmt_int_rate(row["rate"]))
            _el(item, "vergi", fmt_amount(row["tax"]))

    if partial_lines:
        parent = _el(ozel, "tevkifatUygulananlar")
        for row in partial_lines:
            item = _el(parent, "tevkifatUygulanan")
            _el(item, "islemTuru", row["code"] or "204")
            _el(item, "matrah", fmt_amount(row["base"]))
            _el(item, "oran", fmt_int_rate(row["rate"]))
            _el(item, "tevkifatOrani", row["wh_rate"] or "5/10")
            _el(item, "vergi", fmt_amount(row["tax"]))

    if vendor_lines:
        parent = _el(ozel, "kesintiler")
        for row in vendor_lines:
            item = _el(parent, "kesinti")
            _el(item, "islemTuru", row["code"] or "204")
            if row.get("soyadi"):
                _el(item, "soyadi", row["soyadi"])
            if row.get("adi"):
                _el(item, "adi", row["adi"])
            if row.get("tckn"):
                _el(item, "tcKimlikNo", row["tckn"])
            elif row.get("vkn"):
                _el(item, "vergiNo", row["vkn"])
            _el(item, "vergiyeTabiMatrah", fmt_amount(row["base"]))
            _el(item, "oran", fmt_int_rate(row["rate"]))
            if row.get("wh_rate"):
                _el(item, "tevkifatOrani", row["wh_rate"])
            _el(item, "tutar", fmt_amount(row["tax"]))
            _el(item, "odemeTuru", row.get("odeme_turu") or "102")

    _el(ozel, "toplamMatrah", fmt_amount(payload["total_base"]))
    _el(ozel, "hesaplanan", fmt_amount(payload["calculated_vat"]))
    _el(ozel, "odenmesiGereken", fmt_amount(payload["payable_vat"]))

    return etree.tostring(root, xml_declaration=True, encoding="ISO-8859-9", pretty_print=True)


def build_muhsgk_xml(header: dict, payload: dict) -> bytes:
    """Build a GİB MUHSGK_22 ISO-8859-9 XML document (tax/withholding section)."""
    root = etree.Element("beyanname", kodVer="MUHSGK_22", paraBirimi="TL")
    _build_genel(root, header)
    ozel = _el(root, "ozel")

    _el(ozel, "subeNo", str(payload.get("sube_no") or "1"))
    summary_lines = payload.get("summary_lines", [])
    payment_lines = payload.get("payment_lines", [])
    has_data = bool(summary_lines) and not payload.get("has_no_declaration")
    # In MUHSGK_22.xsd: 1 = beyan var, 2 = beyan yok
    _el(ozel, "beyanimVarYok", "1" if has_data else "2")

    if has_data:
        parent = _el(ozel, "matrahBildirimleri")
        for row in summary_lines:
            item = _el(parent, "matrahBildirimi")
            _el(item, "turKodu", row["code"] or "022")
            _el(item, "gayrisafiTutar", fmt_amount(row["base"]))
            _el(item, "kesintiTutari", fmt_amount(row["tax"]))

        _el(ozel, "toplamGayrisafiTutar", fmt_amount(payload["total_base"]))
        _el(ozel, "toplamKesintiTutari", fmt_amount(payload["total_withholding"]))
        _el(ozel, "terkinSonrasiTutar", fmt_amount(payload["total_withholding"]))

        stamp_tax = Decimal(fmt_amount(payload.get("payable_stamp_tax", 0)))
        if stamp_tax > 0:
            dv = _el(ozel, "damgaVergileri")
            _el(dv, "tevkifatDamgaVergisi", fmt_amount(stamp_tax))

        if payment_lines:
            parent = _el(ozel, "odemeBildirimleri")
            for row in payment_lines:
                item = _el(parent, "odemeBildirimi")
                _el(item, "soyadi", row["soyadi"])
                if row.get("adi"):
                    _el(item, "adi", row["adi"])
                _el(item, "adres", row["adres"][:100])
                if row.get("tckn"):
                    _el(item, "tcKimlikNo", row["tckn"])
                elif row.get("vkn"):
                    _el(item, "vkno", row["vkn"])
                _el(item, "turKodu", row["code"] or "022")
                _el(item, "gayrisafiTutar", fmt_amount(row["base"]))
                _el(item, "odemeTur", row.get("doc_type") or "4")
                if row.get("doc_date"):
                    _el(item, "odemeTarih", row["doc_date"])
                if row.get("doc_number"):
                    _el(item, "odemeSeriSiraNo", row["doc_number"][:30])
                _el(item, "kesintiTutari", fmt_amount(row["tax"]))

        _el(ozel, "matrah", fmt_amount(payload["total_base"]))
        _el(ozel, "tahakkukEden", fmt_amount(payload["total_withholding"]))
        _el(ozel, "odenecek", fmt_amount(payload["payable_tax"]))
        if stamp_tax > 0:
            _el(ozel, "odenecekDamgaVergisi", fmt_amount(stamp_tax))

    return etree.tostring(root, xml_declaration=True, encoding="ISO-8859-9", pretty_print=True)


def build_damga_xml(header: dict, payload: dict) -> bytes:
    """Build a GİB DAMGA_5 ISO-8859-9 XML document."""
    root = etree.Element("beyanname", kodVer="DAMGA_5", paraBirimi="TL")
    _build_genel(root, header)
    ozel = _el(root, "ozel")

    paper_lines = payload.get("paper_lines", [])
    if paper_lines:
        parent = _el(ozel, "duzenlenenKagitlar")
        for idx, row in enumerate(paper_lines, 1):
            item = _el(parent, "duzenlenenKagit")
            _el(item, "siraNo", str(idx))
            _el(item, "duzenlemeTarihi", row["doc_date"])
            _el(item, "no", (row.get("doc_number") or str(idx))[:20])
            _el(item, "turu", row["code"] or "101")
            if row.get("description"):
                _el(item, "aciklama", row["description"][:100])
            if Decimal(fmt_amount(row.get("base", 0))) > 0:
                _el(item, "icerdigiBelliPara", fmt_amount(row["base"]))
            _el(item, "damgaVergisi", fmt_amount(row["tax"]))
        if Decimal(fmt_amount(payload.get("total_base", 0))) > 0:
            _el(ozel, "toplamIcerdigiBelliPara", fmt_amount(payload["total_base"]))

    _el(ozel, "toplamDamgaVergisi", fmt_amount(payload.get("total_tax", 0)))
    return etree.tostring(root, xml_declaration=True, encoding="ISO-8859-9", pretty_print=True)


def get_xsd_schema(declaration_type: str) -> etree.XMLSchema:
    """Load and cache the official GİB XMLSchema for declaration_type."""
    if declaration_type not in SCHEMA_META:
        raise ValueError(f"Unsupported declaration type: {declaration_type}")
    schema = _SCHEMA_CACHE.get(declaration_type)
    if schema is None:
        _, filename = SCHEMA_META[declaration_type]
        xsd_path = XSD_DIR / filename
        doc = etree.parse(str(xsd_path))
        schema = etree.XMLSchema(doc)
        _SCHEMA_CACHE[declaration_type] = schema
    return schema


def validate_gib_xml(declaration_type: str, xml_bytes: bytes) -> tuple[bool, str]:
    """Validate XML bytes against the bundled official GİB XSD schema."""
    try:
        doc = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError as exc:
        return False, f"XML syntax error: {exc}"
    schema = get_xsd_schema(declaration_type)
    if schema.validate(doc):
        return True, f"Valid against {SCHEMA_META[declaration_type][1]}"
    errors = "\n".join(str(err) for err in schema.error_log)
    return False, errors
