# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Sale Project Enterprise",
    "version": "20.0.1.0.0",
    "category": "Sales/Sales",
    "summary": "Color-coded margin grids for Analytic Reporting and project margins",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "sale_project",
        "project_enterprise",
        "analytic_enterprise",
    ],
    "auto_install": ["sale_project"],
    "installable": True,
    "application": False,
    "data": [
        "views/account_analytic_line_views.xml",
    ],
    "assets": {
        "web.assets_backend_lazy": [
            "sale_project_enterprise/static/src/views/margin_analytic_line_grid.js",
            "sale_project_enterprise/static/src/views/margin_analytic_line_grid.scss",
        ],
    },
}