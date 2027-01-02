# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Audit log for AI field generations."""

from __future__ import annotations

from odoo import fields, models


class CompleteAiFieldLog(models.Model):
    _name = "complete.ai.field.log"
    _description = "AI Field Log"
    _order = "id desc"

    config_id = fields.Many2one(
        "complete.ai.field", string="AI Field", ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one("res.users", string="User", default=lambda self: self.env.user)
    res_model = fields.Char(string="Record Model", required=True)
    res_id = fields.Integer(string="Record ID", index=True)
    status = fields.Selection(
        selection=[
            ("success", "Success"),
            ("error", "Error"),
            ("skipped", "Skipped"),
        ],
        required=True,
        index=True,
    )
    raw_output = fields.Text(string="AI Output")
    error_message = fields.Text()
