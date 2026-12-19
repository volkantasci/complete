# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    commission_automatic_po_frequency = fields.Selection(
        selection=[
            ("manually", "Manually"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("quarterly", "Quarterly"),
        ],
        string="Automatic PO frequency",
        required=True,
        default="monthly",
    )
    commission_po_minimum = fields.Monetary(
        string="Minimum PO amount total",
        currency_field="currency_id",
    )
