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


class FieldServiceBillingAnalysis(models.Model):
    _inherit = "planning.analysis.report"  # warranty column

    under_warranty = fields.Boolean(string="Under Warranty", readonly=True)

    def _select(self):
        if not _fsm_column_exists(self.env, "planning_slot", "under_warranty"):
            return super()._select()
        return super()._select() + ", s.under_warranty AS under_warranty"

    def init(self):
        if not _fsm_column_exists(self.env, "planning_slot", "under_warranty"):
            return
        return super().init()
