# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Project Gantt",
    "summary": (
        "Gantt timeline scheduling with task start dates and dependency arrows "
        "on Odoo Community project tasks"
    ),
    "version": "20.0.1.0.0",
    "category": "Services/Project",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["web_gantt", "project"],
    "data": [
        "views/project_task_gantt_views.xml",
    ],
    "installable": True,
    "application": False,
}
