# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Quality Worksheets for Work Orders",
    "version": "20.0.1.0.0",
    "category": "Manufacturing/Quality",
    "summary": "Enables property-based quality worksheet steps inside Shop Floor work orders.",
    "description": (
        "Connects native quality control worksheet templates with manufacturing work-order "
        "steps, automatically initializing a backing check wizard when validated standalone, "
        "advancing the step chain upon completion, and exposing worksheet actions in Shop Floor."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "quality_control_worksheet",
        "quality_mrp_workorder",
    ],
    "data": [
        "views/quality_point_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "quality_mrp_workorder_worksheet/static/src/**/*",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
