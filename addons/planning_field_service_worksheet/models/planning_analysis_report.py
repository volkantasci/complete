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

    def init(self):
        self.env.cr.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'planning_slot' AND column_name = 'worksheet_template_id'"
        )
        if not self.env.cr.fetchone():
            return
        return super().init()
