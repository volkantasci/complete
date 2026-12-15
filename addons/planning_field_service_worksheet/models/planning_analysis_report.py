# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceWorksheetAnalysis(models.Model):
    _inherit = "planning.analysis.report"

    worksheet_template_id = fields.Many2one(
        "worksheet.template", string="Worksheet Template", readonly=True
    )

    def _select(self):
        return super()._select() + ", s.worksheet_template_id AS worksheet_template_id"
