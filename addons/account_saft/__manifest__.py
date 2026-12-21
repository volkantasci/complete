# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Standard Audit File for Tax Base module",
    "summary": "SAF-T General Ledger warnings, data extractors, and generic XML report template",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_reports"],
    "data": [
        "data/saft_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_saft/static/src/xml/saft_warnings.xml",
        ],
    },
    "installable": True,
    "application": False,
}
