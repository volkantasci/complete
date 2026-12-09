# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

from .quality_check import QC_TEMPLATE_DOMAIN, QC_TEMPLATE_MODEL


class QcWsQualityPoint(models.Model):
    _inherit = "quality.point"

    worksheet_template_id = fields.Many2one(
        QC_TEMPLATE_MODEL, "Template", domain=QC_TEMPLATE_DOMAIN, index=True
    )
    worksheet_success_conditions = fields.Char("Success Conditions")
    currency_id = fields.Many2one(
        "res.currency", "Currency", related="worksheet_template_id.currency_id"
    )
