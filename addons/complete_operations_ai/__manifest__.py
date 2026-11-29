# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Operations AI",
    "summary": "AI diagnostics for Maintenance, Quality CAPA, and Manufacturing Assistant",
    "version": "20.0.1.0.0",
    "category": "Manufacturing/Manufacturing",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "complete_ai_gateway",
        "maintenance",
        "mrp",
        "quality_control_oca",
    ],
    "data": [
        "views/operations_ai_views.xml",
    ],
    "installable": True,
    "application": False,
}
