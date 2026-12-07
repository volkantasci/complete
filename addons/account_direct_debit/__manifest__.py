# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Direct Debit Mandates",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Direct debit mandate lifecycle, printable PDF forms, and expiry alerts",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["account", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/cron_data.xml",
        "data/mail_template_data.xml",
        "report/mandate_report.xml",
        "wizard/mandate_send_wizard_views.xml",
        "views/direct_debit_mandate_views.xml",
        "views/account_views.xml",
        "views/report_invoice.xml",
    ],
    "installable": True,
    "application": False,
}
