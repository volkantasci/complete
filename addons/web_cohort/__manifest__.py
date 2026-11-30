# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Cohort View",
    "summary": "Retention and churn cohort analysis view framework",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["web"],
    "auto_install": True,
    "installable": True,
    "assets": {
        "web.assets_backend_lazy": [
            "web_cohort/static/src/**/*",
            ("remove", "web_cohort/static/src/**/*.dark.scss"),
        ],
        "web.assets_backend_lazy_dark": [
            "web_cohort/static/src/**/*.dark.scss",
        ],
    },
}
