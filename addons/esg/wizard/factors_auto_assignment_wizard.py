# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

from ..models.account_account import ESG_VALID_ACCOUNT_TYPES


class FactorsAutoAssignmentWizard(models.TransientModel,):
    _name = "factors.auto.assignment.wizard"
    _description = "Automatic Emission Factor Assignment Wizard"

    start_date = fields.Date(
        string="Start Date", required=True, default=fields.Date.context_today
    )
    end_date = fields.Date(string="End Date", required=True, default=fields.Date.context_today)
    replace_previous_factors = fields.Boolean(string="Replace Previous Factors", default=False)

    def action_save(self):
        self.ensure_one()
        lines = self.env["account.move.line"].search(
            [
                ("parent_state", "=", ("posted")),
                ("date", ">=", self.start_date),
                ("date", "<=", self.end_date),
                ("company_id", "in", self.env.companies.ids or [self.env.company.id]),
                ("account_id.account_type", "in", list(ESG_VALID_ACCOUNT_TYPES)),
                ("display_type", "not in", ("line_section", "line_subsection", "line_note")),
            ]
        )
        lines._assign_factors_to_move_lines(
            replace_previous_factors=self.replace_previous_factors
        )
        return {"type": "ir.actions.act_window_close"}
