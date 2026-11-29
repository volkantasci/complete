# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""GİB e-Beyanname classification fields on account.tax."""

from __future__ import annotations

from odoo import fields, models

# Default GİB partial VAT withholding transaction codes by fraction when not set on the tax.
DEFAULT_KDV1_WH_CODE_BY_FRACTION = {
    "2/10": "627",
    "3/10": "625",
    "4/10": "601",
    "5/10": "604",
    "7/10": "603",
    "9/10": "602",
    "10/10": "650",
}

DEFAULT_KDV2_WH_CODE_BY_FRACTION = {
    "2/10": "227",
    "3/10": "225",
    "4/10": "201",
    "5/10": "204",
    "7/10": "203",
    "9/10": "202",
    "10/10": "150",
}

# Standard CE l10n_tr withholding tag prefixes -> fraction strings
WH_TAG_FRACTIONS = ("2_10", "3_10", "4_10", "5_10", "7_10", "9_10", "10_10")


class AccountTax(models.Model):
    _inherit = "account.tax"

    tr_gib_kdv1_code = fields.Char(
        string="GİB KDV-1 Code",
        size=10,
        help=(
            "Official GİB KDV-1 transaction, exemption, or deduction code "
            "(e.g. 1100 domestic sales, 301 export, 604 partial withholding, 108 domestic input)."
        ),
    )
    tr_gib_kdv2_code = fields.Char(
        string="GİB KDV-2 Code",
        size=10,
        help=(
            "Official GİB KDV-2 transaction code for reverse-charge / withheld purchase VAT "
            "(e.g. 201..228 partial withholding, 101..150 full withholding)."
        ),
    )
    tr_gib_kdv_tevkifat_rate = fields.Char(
        string="GİB VAT Withholding Rate",
        size=10,
        help="Withholding fraction as accepted by GİB (e.g. 2/10, 4/10, 5/10, 7/10, 9/10, 10/10).",
    )
    tr_gib_muhsgk_code = fields.Char(
        string="GİB MUHSGK Payment Type Code",
        size=10,
        help=(
            "Official GİB MUHSGK turKodu for income tax withholding "
            "(e.g. 022 freelance GVK 94/2-b, 041 rent GVK 94/5-a, 021 copyright GVK 94/2-a)."
        ),
    )
    tr_gib_damga_code = fields.Char(
        string="GİB Stamp Tax Paper Code",
        size=10,
        help=(
            "Official GİB DAMGA_5 turu code for stamp tax papers "
            "(e.g. 101 contracts 0.948%, 102 commitments 0.759%, 104 leases 0.189%)."
        ),
    )

    def _tr_gib_tag_names(self) -> set[str]:
        """Return bare tag names (without leading +/-) across this tax's repartition lines."""
        self.ensure_one()
        names: set[str] = set()
        for rep in self.repartition_line_ids:
            for tag in rep.tag_ids:
                raw = (tag.name or "").strip()
                if raw and raw[0] in ("+", "-"):
                    raw = raw[1:]
                if raw:
                    names.add(raw)
        return names

    def _tr_gib_infer_wh_fraction(self) -> str:
        """Infer a VAT withholding fraction (e.g. '5/10') from explicit field or CE l10n_tr tags."""
        self.ensure_one()
        if self.tr_gib_kdv_tevkifat_rate:
            return self.tr_gib_kdv_tevkifat_rate.strip()
        tags = self._tr_gib_tag_names()
        for frac_tag in WH_TAG_FRACTIONS:
            for t in tags:
                if t.endswith(f"_{frac_tag}"):
                    return frac_tag.replace("_", "/")
        return ""

    def _tr_gib_is_muhsgk_withholding(self) -> bool:
        """True if this tax represents income tax withholding (GVK 94 / KVK 15/30) for MUHSGK."""
        self.ensure_one()
        if self.tr_gib_muhsgk_code:
            return True
        if self.type_tax_use != "purchase" or self.amount_type != "percent" or self.amount >= 0:
            return False
        # CE l10n_tr ships tr_pr_wh_20 ('PR WH 20%', -20%, purchase, no KDV tags)
        tags = self._tr_gib_tag_names()
        if any(t.startswith(("PUR_", "SAL_")) for t in tags):
            return False
        xmlid = self.get_external_id().get(self.id, "")
        if "tr_pr_wh" in xmlid:
            return True
        name_u = (self.name or "").upper()
        return "PR WH" in name_u or "STOPAJ" in name_u or "MUHTASAR" in name_u

    def _tr_gib_resolve_muhsgk_code(self) -> str:
        self.ensure_one()
        if self.tr_gib_muhsgk_code:
            return self.tr_gib_muhsgk_code.strip()
        return "022"

    def _tr_gib_is_stamp_tax(self) -> bool:
        """True if this tax represents Turkish Stamp Tax (Damga Vergisi)."""
        self.ensure_one()
        if self.tr_gib_damga_code:
            return True
        tags = self._tr_gib_tag_names()
        return any(t in {"1_T", "2_T", "3_T", "4_T", "5_T", "6_T"} for t in tags)

    def _tr_gib_resolve_damga_code(self) -> str:
        self.ensure_one()
        if self.tr_gib_damga_code:
            return self.tr_gib_damga_code.strip()
        tags = self._tr_gib_tag_names()
        if "1_T" in tags or "4_T" in tags or abs(self.amount - 0.948) < 0.005:
            return "101"  # Mukavelenameler
        if "2_T" in tags or "5_T" in tags or abs(self.amount - 0.759) < 0.005:
            return "102"  # Taahhütnameler
        if "3_T" in tags or "6_T" in tags or abs(self.amount - 0.189) < 0.005:
            return "104"  # Kira mukavelenameleri
        return "101"
