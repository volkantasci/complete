# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Appraisals",
    "summary": "Employee performance appraisals, weighted SMART goals, and AI feedback synthesis",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Appraisals",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["hr", "mail", "complete_ai_gateway"],
    "data": [
        "security/appraisal_security.xml",
        "security/ir.access.csv",
        "data/appraisal_data.xml",
        "views/appraisal_views.xml",
    ],
    "installable": True,
    "application": False,
}
