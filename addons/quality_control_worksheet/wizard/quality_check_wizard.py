# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class QcWsQualityCheckWizard(models.TransientModel):
    _inherit = "quality.check.wizard"

    worksheet_template_id = fields.Many2one(
        comodel_name="worksheet.template",
        related="current_check_id.worksheet_template_id",
        readonly=True,
    )

    def _open_step_popup(self):
        self.ensure_one()
        if self.current_check_id.test_type == "worksheet":
            return self.current_check_id._open_worksheet_with_wizard(self)
        return super()._open_step_popup()

    def action_generate_next_window(self):
        self.ensure_one()
        return super().action_generate_next_window()

    def action_generate_previous_window(self):
        self.ensure_one()
        return super().action_generate_previous_window()
