# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Audit log for MCP requests."""

from __future__ import annotations

from odoo import fields, models


class CompleteAiMcpLog(models.Model):
    _name = "complete.ai.mcp.log"
    _description = "MCP Audit Log"
    _order = "id desc"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one("res.users", string="User", default=lambda self: self.env.user)
    client_name = fields.Char(string="Client")
    token_id = fields.Many2one("complete.ai.mcp.token", string="API Key", ondelete="set null")
    method = fields.Char(string="JSON-RPC Method", index=True)
    tool_name = fields.Char(string="Tool", index=True)
    model_name = fields.Char(string="Model")
    status = fields.Selection(
        selection=[
            ("success", "Success"),
            ("denied", "Denied"),
            ("error", "Error"),
            ("invalid", "Invalid request"),
        ],
        required=True,
        index=True,
    )
    params_summary = fields.Text(string="Arguments")
    result_summary = fields.Text(string="Result Summary")
    error_message = fields.Text()
    duration_ms = fields.Integer(string="Duration (ms)")
    remote_addr = fields.Char(string="Remote Address")
