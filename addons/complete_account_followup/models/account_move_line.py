# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    followup_is_overdue = fields.Boolean(
        string="Overdue",
        compute="_compute_followup_is_overdue",
        help="Open receivable line whose due date has passed.",
    )

    def _compute_followup_is_overdue(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.followup_is_overdue = bool(
                line.account_id.account_type == "asset_receivable"
                and not line.reconciled
                and line.date_maturity
                and line.date_maturity < today
            )
