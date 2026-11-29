# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Company and settings fields for GİB e-Beyanname declarations."""

from __future__ import annotations

import re

from odoo import api, fields, models

_DIGITS_RE = re.compile(r"\D+")

HSV_SIFAT_SELECTION = [
    ("mukellef", "Taxpayer (Mükellef)"),
    ("kanuni_temsilci", "Legal Representative (Kanuni Temsilci)"),
    ("smmm", "Certified Public Accountant (SMMM / YMM)"),
]


def digits_only(value: str | None) -> str:
    return _DIGITS_RE.sub("", value or "")


def split_turkish_phone(phone: str | None) -> tuple[str, str]:
    """Extract a GİB 3-digit area code and 7-digit local number from a phone string."""
    raw = digits_only(phone)
    if raw.startswith("0090"):
        raw = raw[4:]
    elif raw.startswith("90") and len(raw) >= 12:
        raw = raw[2:]
    if raw.startswith("0") and len(raw) >= 11:
        raw = raw[1:]
    if len(raw) >= 10:
        return raw[:3], raw[3:10]
    return "", ""


def split_ebyn_title(name: str | None) -> tuple[str, str]:
    """Split a legal title or person name into EBYN soyadi (2..30) and optional adi (1..30)."""
    cleaned = " ".join((name or "").split())
    if not cleaned:
        return "MUKELLEF", ""
    if len(cleaned) < 2:
        cleaned = cleaned.ljust(2, ".")
    soyadi = cleaned[:30].strip()
    if len(soyadi) < 2:
        soyadi = cleaned[:2]
    adi = cleaned[30:60].strip() if len(cleaned) > 30 else ""
    return soyadi, adi


def extract_tr_tax_ids(vat: str | None) -> tuple[str, str]:
    """Return (vkn_10, tckn_11) from an Odoo VAT field (with optional TR prefix)."""
    raw = digits_only(vat)
    if len(raw) == 10:
        return raw, ""
    if len(raw) == 11:
        return "", raw
    return "", ""


def format_vd_kodu(tax_office) -> str:
    """Format an l10n_tr.tax.office record as a 6-digit GİB vdKodu."""
    if not tax_office or not tax_office.code:
        return ""
    code = int(tax_office.code)
    if code >= 1000:
        return f"{code:06d}"
    state_digits = digits_only(tax_office.state_code or "")
    if len(state_digits) == 2:
        return f"0{state_digits}{code:03d}"
    return f"{code:06d}"


class ResCompany(models.Model):
    _inherit = "res.company"

    tr_gib_vd_kodu = fields.Char(
        string="GİB Tax Office Code (6 digits)",
        size=6,
        help=(
            "Optional 6-digit GİB tax office code (vdKodu) override. "
            "When empty, it is derived from the company's Turkish Tax Office."
        ),
    )
    tr_gib_phone_area = fields.Char(
        string="GİB Phone Area Code",
        size=3,
        help="3-digit Turkish phone area code for e-Beyanname XML (e.g. 212).",
    )
    tr_gib_phone_number = fields.Char(
        string="GİB Phone Number",
        size=7,
        help="7-digit local phone number for e-Beyanname XML.",
    )
    tr_gib_tic_sicil_no = fields.Char(
        string="Trade Registry Number",
        size=16,
        help="Optional Ticaret Sicil No included in e-Beyanname XML.",
    )
    tr_gib_preparer_partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Declaration Preparer (SMMM / Düzenleyen)",
        help=(
            "Partner representing the accountant or legal representative filing "
            "the declaration. Defaults to the company itself."
        ),
    )
    tr_gib_hsv_sifat = fields.Selection(
        selection=HSV_SIFAT_SELECTION,
        string="Filing Capacity (Sıfat)",
        default="mukellef",
        required=True,
    )
    tr_gib_sube_no = fields.Char(
        string="MUHSGK Branch Code (Şube No)",
        default="1",
        help="Branch number written to MUHSGK <subeNo> (default: 1).",
    )

    def _tr_gib_resolve_vd_kodu(self) -> str:
        self.ensure_one()
        override = digits_only(self.tr_gib_vd_kodu)
        if len(override) == 6:
            return override
        return format_vd_kodu(self.l10n_tr_tax_office_id)

    def _tr_gib_resolve_phone(self, partner=None) -> tuple[str, str]:
        self.ensure_one()
        if partner and partner != self.partner_id:
            area, num = split_turkish_phone(partner.phone)
            if area and num:
                return area, num
        area = digits_only(self.tr_gib_phone_area)
        num = digits_only(self.tr_gib_phone_number)
        if len(area) == 3 and len(num) == 7:
            return area, num
        area, num = split_turkish_phone(self.phone or self.partner_id.phone)
        if area and num:
            return area, num
        return "000", "0000000"

    def _tr_gib_identity_dict(self, partner=None) -> dict[str, str]:
        """Build a GİB kimlikBilgileri_type dictionary for a company or preparer partner."""
        self.ensure_one()
        target = partner or self.partner_id
        vat_src = target.vat or (self.vat if target == self.partner_id else "")
        vkn, tckn = extract_tr_tax_ids(vat_src)
        soyadi, adi = split_ebyn_title(target.name)
        area, tel = self._tr_gib_resolve_phone(target)
        data = {
            "vergiNo": vkn,
            "soyadi": soyadi,
            "adi": adi,
            "tcKimlikNo": tckn,
            "ticSicilNo": (
                self.tr_gib_tic_sicil_no.strip()
                if target == self.partner_id and self.tr_gib_tic_sicil_no
                else ""
            ),
            "eposta": (target.email or "").strip()[:50],
            "alanKodu": area,
            "telNo": tel,
        }
        return data


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    tr_gib_vd_kodu = fields.Char(related="company_id.tr_gib_vd_kodu", readonly=False)
    tr_gib_phone_area = fields.Char(related="company_id.tr_gib_phone_area", readonly=False)
    tr_gib_phone_number = fields.Char(related="company_id.tr_gib_phone_number", readonly=False)
    tr_gib_tic_sicil_no = fields.Char(related="company_id.tr_gib_tic_sicil_no", readonly=False)
    tr_gib_preparer_partner_id = fields.Many2one(
        related="company_id.tr_gib_preparer_partner_id", readonly=False
    )
    tr_gib_hsv_sifat = fields.Selection(related="company_id.tr_gib_hsv_sifat", readonly=False)
    tr_gib_sube_no = fields.Char(related="company_id.tr_gib_sube_no", readonly=False)

    @api.onchange("tr_gib_vd_kodu")
    def _onchange_tr_gib_vd_kodu(self):
        if self.tr_gib_vd_kodu:
            self.tr_gib_vd_kodu = digits_only(self.tr_gib_vd_kodu)[:6]
