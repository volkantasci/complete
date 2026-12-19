# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    commission_automatic_po_frequency = fields.Selection(
        related="company_id.commission_automatic_po_frequency",
        readonly=False,
        required=True,
    )
    commission_po_minimum = fields.Monetary(
        related="company_id.commission_po_minimum",
        currency_field="currency_id",
        readonly=False,
    )
