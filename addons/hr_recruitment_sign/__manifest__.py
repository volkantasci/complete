# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Recruitment - Signature",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Recruitment",
    "summary": "Request applicant signatures and carry history onto hired employees",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["hr_recruitment", "hr_sign"],
    "data": [
        "security/hr_recruitment_sign_security.xml",
        "security/ir.access.csv",
        "data/recruitment_sign_templates.xml",
        "wizard/applicant_sign_wizard_views.xml",
        "views/applicant_sign_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
