# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Batch Payments",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Group customer and vendor payments into batches for bank deposit and file export",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["account", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/batch_sequence.xml",
        "report/batch_payment_report.xml",
        "wizard/batch_error_wizard_views.xml",
        "views/batch_payment_views.xml",
        "views/account_payment_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
}
