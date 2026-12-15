# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


def _fsm_column_exists(env, table, column):
    env.cr.execute(
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_name = %s AND column_name = %s",
        [table, column],
    )
    return bool(env.cr.fetchone())


class FieldServiceWorksheetAnalysis(models.Model):
    _inherit = "planning.analysis.report"

    worksheet_template_id = fields.Many2one(
        "worksheet.template", string="Worksheet Template", readonly=True
    )

    def _select(self):
        if not _fsm_column_exists(self.env, "planning_slot", "worksheet_template_id"):
            return super()._select()
        return super()._select() + ", s.worksheet_template_id AS worksheet_template_id"
