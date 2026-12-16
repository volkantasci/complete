# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "SEPA Payments for Payroll",
    "summary": "SEPA ISO 20022 pain.001 salary payment files from pay runs",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Payroll",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["hr_payroll", "account_iso20022"],
    "data": [
        "data/hr_payroll_warning_data.xml",
        "views/hr_payrun_views.xml",
    ],
    "uninstall_hook": "_hr_payroll_account_iso20022_uninstall_hook",
    "installable": True,
    "application": False,
}
