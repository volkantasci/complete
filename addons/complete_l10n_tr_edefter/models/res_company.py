# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Company-level GİB e-Defter metadata and ResConfigSettings bindings."""

from __future__ import annotations

import re

from odoo import fields, models


def normalize_tr_identifier(vat: str | None) -> str:
    """Return 10-digit VKN or 11-digit TCKN stripped of whitespace and TR prefix."""
    if not vat:
        return ""
    cleaned = re.sub(r"\s+", "", vat.strip()).upper()
    if cleaned.startswith("TR"):
        cleaned = cleaned[2:]
    digits = re.sub(r"\D", "", cleaned)
    return digits if len(digits) in (10, 11) else ""


def extract_building_number(street: str | None, fallback: str = "") -> str:
    """Extract a building number from a Turkish street string or return fallback."""
    if fallback and fallback.strip():
        return fallback.strip()
    if not street:
        return ""
    match = re.search(r"(?:NO|NO\.|NO:|#|/)\s*([0-9A-Za-z/-]+)", street, flags=re.IGNORECASE)
    if match:
        return match.group(1)
    tokens = street.strip().split()
    if tokens and any(ch.isdigit() for ch in tokens[-1]):
        return tokens[-1]
    return ""


class ResCompany(models.Model):
    _inherit = "res.company"

    tr_edefter_nace_code = fields.Char(
        string="e-Defter NACE Activity Code",
        help="NACE Rev.2 economic activity code written to gl-bus:businessDescription.",
    )
    tr_edefter_building_no = fields.Char(
        string="e-Defter Building No.",
        help="Building / door number written to gl-bus:organizationBuildingNumber.",
    )
    tr_edefter_branch_no = fields.Char(
        string="e-Defter Branch No. (4 digits)",
        size=4,
        help="Optional 4-digit GİB branch number (Şube No); requires Branch Name when set.",
    )
    tr_edefter_branch_name = fields.Char(
        string="e-Defter Branch Name",
        help="Optional GİB branch name (Şube Adı, minimum 2 characters); requires Branch No.",
    )
    tr_edefter_accountant_partner_id = fields.Many2one(
        "res.partner",
        string="e-Defter Accountant (SMMM / YMMM)",
        help="Certified accountant written to gl-bus:accountantInformation.",
    )
    tr_edefter_accountant_contract = fields.Char(
        string="Accountant Engagement Description",
        help=(
            "Engagement contract summary written to "
            "gl-bus:accountantEngagementTypeDescription (e.g. 'SMMM sözleşmesi, 2026-01-01, M1')."
        ),
    )
    tr_edefter_software_vkn = fields.Char(
        string="Software Vendor VKN",
        default="0000000000",
        help="10-digit software vendor VKN used in gl-bus:sourceApplication.",
    )
    tr_edefter_software_vendor = fields.Char(
        string="Software Vendor Title",
        default="Complete",
        help="Software vendor name used in gl-bus:sourceApplication.",
    )
    tr_edefter_creator_name = fields.Char(
        string="e-Defter Creator Name",
        help="Person name written to gl-bus:creator; defaults to the generating user.",
    )
    tr_edefter_include_tax_detail = fields.Boolean(
        string="Include Berat Tax Detail (391/191/600/601/602)",
        default=True,
        help=(
            "Standard Turkish Uniform Chart taxpayers must always include the 10-line "
            "391/191/600/601/602 tax detail block in Berat files. Uncheck only for special "
            "taxpayers whose chart omits those accounts (VERGI_DETAYSIZ)."
        ),
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    tr_edefter_nace_code = fields.Char(
        related="company_id.tr_edefter_nace_code",
        readonly=False,
    )
    tr_edefter_building_no = fields.Char(
        related="company_id.tr_edefter_building_no",
        readonly=False,
    )
    tr_edefter_branch_no = fields.Char(
        related="company_id.tr_edefter_branch_no",
        readonly=False,
    )
    tr_edefter_branch_name = fields.Char(
        related="company_id.tr_edefter_branch_name",
        readonly=False,
    )
    tr_edefter_accountant_partner_id = fields.Many2one(
        related="company_id.tr_edefter_accountant_partner_id",
        readonly=False,
    )
    tr_edefter_accountant_contract = fields.Char(
        related="company_id.tr_edefter_accountant_contract",
        readonly=False,
    )
    tr_edefter_software_vkn = fields.Char(
        related="company_id.tr_edefter_software_vkn",
        readonly=False,
    )
    tr_edefter_software_vendor = fields.Char(
        related="company_id.tr_edefter_software_vendor",
        readonly=False,
    )
    tr_edefter_creator_name = fields.Char(
        related="company_id.tr_edefter_creator_name",
        readonly=False,
    )
    tr_edefter_include_tax_detail = fields.Boolean(
        related="company_id.tr_edefter_include_tax_detail",
        readonly=False,
    )
