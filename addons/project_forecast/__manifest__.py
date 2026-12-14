# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Project Planning",
    "summary": "Link projects and tasks to workforce planning shifts, templates and schedules",
    "version": "20.0.1.0.0",
    "category": (
        "Services/Project"
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["project", "planning", "web_grid"],
    "data": [
        "security/project_forecast_security.xml",
        "security/ir.access.csv",
        "views/planning_views.xml",
        "views/planning_template_views.xml",
        "views/planning_analysis_views.xml",
        "views/project_views.xml",
    ],
    "assets": {
        "web.assets_backend_lazy": [
            "project_forecast/static/src/views/forecast_gantt.js",
        ],
    },
    "auto_install": False,
    "application": False,
    "installable": True,
    "uninstall_hook": "_uninstall_hook",
}