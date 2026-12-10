# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Enterprise Maintenance",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Maintenance",
    "summary": "Equipment planning timeline Gantt view for Maintenance requests",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "web_gantt",
        "maintenance",
    ],
    "data": [
        "views/maintenance_gantt_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "maintenance_enterprise/static/src/maintenance_request_gantt.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
