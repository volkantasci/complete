# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    quality_check_ids = fields.One2many("quality.check", "move_line_id", string="Quality Checks")
    check_state = fields.Selection(
        selection=[
            ("no_checks", "No Checks"),
            ("in_progress", "In Progress"),
            ("pass", "Passed"),
            ("fail", "Failed"),
        ],
        string="Check State",
        compute="_compute_check_state",
    )

    @api.depends("quality_check_ids.quality_state")
    def _compute_check_state(self):
        for line in self:
            states = set(line.quality_check_ids.mapped("quality_state"))
            if not states:
                line.check_state = "no_checks"
            elif "fail" in states:
                line.check_state = "fail"
            elif "none" in states:
                line.check_state = "in_progress"
            else:
                line.check_state = "pass"

    def _unlink_quality_check(self):
        checks = self.env["quality.check"].search(
            [("move_line_id", "in", self.ids), ("quality_state", "=", "none")]
        )
        if checks:
            checks.unlink()
        return True

    def unlink(self):
        self._unlink_quality_check()
        return super().unlink()

    def action_open_quality_check_wizard(self):
        self.ensure_one()
        checks = self.quality_check_ids.filtered(lambda c: c.quality_state == "none")
        if not checks:
            checks = self.quality_check_ids
        return checks.action_open_quality_check_wizard()
