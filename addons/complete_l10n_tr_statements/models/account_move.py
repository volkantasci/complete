# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

# the closing accounts of the uniform chart: 690 Dönem Kârı veya Zararı, 692 Dönem Net Kârı veya
# Zararı; an entry with a line on them transfers the period's result (6 to 690, 690 and 691 to
# 692, 692 to 590/591)
RESULT_CLOSING_PREFIXES = ("690", "692")


class AccountMove(models.Model):
    _inherit = "account.move"

    tr_st_result_closing = fields.Boolean(
        string="Result Closing Entry (Türkiye)",
        compute="_compute_tr_st_result_closing",
        store=True,
        index=True,
        help="The entry has a line on 690 or 692: it transfers the period's result and is left "
        "out of the income statement.",
    )

    @api.depends("line_ids.account_id", "company_id")
    def _compute_tr_st_result_closing(self):
        for move in self:
            # account.code is company-dependent: read it in the move's company
            codes = move.line_ids.account_id.with_company(move.company_id).mapped("code")
            move.tr_st_result_closing = any(
                (code or "").startswith(RESULT_CLOSING_PREFIXES) for code in codes
            )
