# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceBillingAnalysis(models.Model):
    _inherit = "planning.analysis.report"

    under_warranty = fields.Boolean(string="Under Warranty", readonly=True)

    def _select(self):
        extra = ", s.under_warranty AS under_warranty"
        if "under_warranty" in self.env["planning.slot"]._fields:
            return super()._select() + extra
        return super()._select() + ", FALSE AS under_warranty"

    def init(self):
        self.env.cr.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'planning_slot' AND column_name = 'under_warranty'"
        )
        if not self.env.cr.fetchone():
            return
        return super().init()
