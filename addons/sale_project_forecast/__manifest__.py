# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Sale Project Forecast",
    "summary": "Bridge Sale Planning and Project Planning on generated shifts",
    "version": "20.0.1.0.0",
    "category": "Sales/Sales",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["sale_planning", "sale_project", "project_forecast"],
    "data": [
        "views/planning_slot_views.xml",
    ],
    "auto_install": True,
    "application": False,
    "installable": True,
}