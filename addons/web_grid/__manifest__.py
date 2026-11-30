# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Grid View",
    "summary": "Editable 2D time-bucketed matrix grid view framework",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["web"],
    "auto_install": True,
    "data": [],
    "assets": {
        "web.assets_backend": [
            "web_grid/static/src/**/*",
            ("remove", "web_grid/static/src/**/*.dark.scss"),
        ],
        "web.assets_web_dark": [
            "web_grid/static/src/**/*.dark.scss",
        ],
    },
    "installable": True,
    "application": False,
}
