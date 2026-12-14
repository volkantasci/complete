# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Timesheet and Planning",
    "summary": "Compare planned shifts against logged timesheets across projects",
    "version": "20.0.1.0.0",
    "category": (
        "Services/Timesheets"
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["timesheet_grid", "project_forecast"],
    "data": [
        "security/ir.access.csv",
        "views/"
        "planning_slot_views.xml",
        "views/planning_analysis_views.xml",
        "views/project_timesheet_forecast_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "project_timesheet_forecast/static/src/views/timesheet_grid_forecast_patch.js",
        ],
    },
    "auto_install": True,
    "application": False,
    "installable": True,
    "uninstall_hook": "_uninstall_hook",
}