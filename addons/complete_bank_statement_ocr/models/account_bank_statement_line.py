# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""OCR metadata fields on account.bank.statement.line."""

from __future__ import annotations

from odoo import fields, models


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    ocr_line_key = fields.Char(string="OCR Line Key", copy=False, index=True, readonly=True)
    ocr_match_state = fields.Selection(
        selection=[("matched", "Matched"), ("unmatched", "Unmatched Line")],
        string="OCR Match",
        copy=False,
        readonly=True,
        index=True,
    )
