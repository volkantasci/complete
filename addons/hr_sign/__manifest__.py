# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Contract - Signature",
    "version": "20.0.1.0.0",
    "category": "Human Resources",
    "summary": "Send and track signature requests for employees, versions, and activity plans",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["hr", "sign"],
    "data": [
        "security/hr_sign_security.xml",
        "security/ir.access.csv",
        "data/hr_sign_data.xml",
        "wizard/contract_sign_wizard_views.xml",
        "views/hr_sign_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
