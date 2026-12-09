# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class QcWsQualityPoint(models.Model):
    _inherit = "quality.point"

    worksheet_template_id = fields.Many2one(
        comodel_name="worksheet.template",
        string="Template",
        index=True,
        domain=(
            "[('res_model', '=', 'quality.check'), "
            "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
        ),
    )
    worksheet_success_conditions = fields.Char(string="Success Conditions")
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="worksheet_template_id.currency_id",
        string="Currency",
    )
