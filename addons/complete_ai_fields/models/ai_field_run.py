# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Persisted summary of a scheduled/batch AI field generation run."""

from __future__ import annotations

from odoo import fields, models


class CompleteAiFieldRun(models.Model):
    _name = "complete.ai.field.run"
    _description = "AI Field Generation Run"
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
    run_type = fields.Selection(
        selection=[("scheduled", "Scheduled Action"), ("manual", "Manual")],
        default="scheduled",
        required=True,
    )
    processed_count = fields.Integer(string="Records Processed")
    updated_count = fields.Integer(string="Records Updated")
    skipped_count = fields.Integer(string="Records Skipped")
    error_count = fields.Integer(string="Records in Error")
    error_summary = fields.Text()
