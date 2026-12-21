# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    unspsc_code_id = fields.Many2one(
        comodel_name="product.unspsc.code",
        string="UNSPSC Category",
        domain=[("applies_to", "=", "product")],
        ondelete="restrict",
    )
