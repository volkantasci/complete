# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Analytic Accounting Enterprise",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "web_grid",
        "analytic",
        "account",
    ],
    "auto_install": True,
    "installable": True,
    "application": False,
    "data": [
        "views/analytic_line_views.xml",
    ],
    "assets": {
        "web.assets_backend_lazy": [
            "analytic_enterprise/static/src/analytic_line_grid_model.js",
            "analytic_enterprise/static/src/analytic_line_grid_view.js",
        ],
    },
}