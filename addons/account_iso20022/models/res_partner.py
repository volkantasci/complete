# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class CompleteIso20022Partner(models.Model):
    _inherit = "res.partner"

    iso20022_lei = fields.Char(
        string="LEI",
        compute="_compute_iso20022_lei",
        inverse="_inverse_iso20022_lei",
        help="Legal Entity Identifier used for ISO20022 credit transfers.",
    )
    iso20022_lei_fallback = fields.Char(
        string="LEI (fallback storage)",
        copy=False,
        help="Technical persistence of the LEI when the localization "
             "additional identifier helpers are not available.",
    )

    def _compute_iso20022_lei(self) -> None:
        for partner in self:
            lei = False
            get_additional = getattr(
                partner,
                "_get_additional_identifier",
                None,
            )
            if callable(get_additional):
                lei = get_additional("LEI")
            if not lei:
                # Safe fallback: local persistent storage.
                lei = partner.iso20022_lei_fallback
            partner.iso20022_lei = lei

    def _inverse_iso20022_lei(self) -> None:
        for partner in self:
            partner_setter = getattr(partner, "_set_additional_identifier", None)
            if callable(partner_setter):
                partner_setter("LEI", partner.iso20022_lei or False)
            else:
                partner.sudo().write({
                    "iso20022_lei_fallback": partner.iso20022_lei or False,
                })