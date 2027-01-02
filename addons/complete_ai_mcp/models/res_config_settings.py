# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Settings for the MCP server: enable toggle, endpoint description, rate limit."""

from __future__ import annotations

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    complete_ai_mcp_enabled = fields.Boolean(
        string="Enable MCP Server",
        config_parameter="complete_ai_mcp.enabled",
        help="Expose the /mcp/1 endpoint. Disabled by default.",
    )
    complete_ai_mcp_rate_limit = fields.Integer(
        string="Requests per Minute per Key",
        config_parameter="complete_ai_mcp.rate_limit",
        default=60,
        help=(
            "Default number of tool calls allowed per minute for one API key "
            "(0 disables the limit)."
        ),
    )
    complete_ai_mcp_allowed_origins = fields.Char(
        string="Allowed Origins",
        config_parameter="complete_ai_mcp.allowed_origins",
        help=(
            "Comma separated Origin header values accepted for browser-originated "
            "requests. Empty means no Origin header is accepted (server-to-server only)."
        ),
    )
