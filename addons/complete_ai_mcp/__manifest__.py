# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete AI MCP Server",
    "summary": (
        "Expose an allow-listed set of Odoo models to external MCP clients "
        "(JSON-RPC 2.0 over HTTP: initialize, tools/list, tools/call)"
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/AI",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["base_setup", "web"],
    "data": [
        "security/ai_mcp_security.xml",
        "security/ir.access.csv",
        "views/complete_ai_mcp_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": False,
}
