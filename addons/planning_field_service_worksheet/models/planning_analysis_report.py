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
    _inherit = "planning.analysis.report"  # adds worksheet column

    worksheet_template_id = fields.Many2one(  # analysis column
        comodel_name="worksheet.template",
        string="Worksheet Template",
        readonly=True,
    )

    def _select(self):
        if not _fsm_column_exists(self.env, "planning_slot", "worksheet_template_id"):
            return super()._select()
        return super()._select() + ", s.worksheet_template_id AS worksheet_template_id"

    def init(self):
        self.env.cr.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'planning_slot' AND column_name = 'worksheet_template_id'"
        )
        if not self.env.cr.fetchone():
            return
        return super().init()
