# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Cohort View",
    "version": "20.0.1.0.0",
    "category": "Hidden/Tools",
    "summary": "Retention and churn lifecycle cohort analysis view for Odoo 20 Community",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["web"],
    "data": [],
    "assets": {
        "web.assets_backend": [
            "complete_web_cohort/static/src/cohort/cohort_arch_parser.js",
            "complete_web_cohort/static/src/cohort/cohort_controller.js",
            "complete_web_cohort/static/src/cohort/cohort_controller.xml",
            "complete_web_cohort/static/src/cohort/cohort_controller.scss",
            "complete_web_cohort/static/src/cohort/cohort_view.js",
        ],
    },
    "installable": True,
    "application": False,
}
