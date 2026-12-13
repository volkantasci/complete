# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    iso20022_orgid_id = fields.Char(
        related="company_id.iso20022_orgid_id",
        readonly=False,
    )
    iso20022_orgid_issr = fields.Char(
        related="company_id.iso20022_orgid_issr",
        readonly=False,
    )
    iso20022_initiating_party_name = fields.Char(
        related="company_id.iso20022_initiating_party_name",
        readonly=False,
    )