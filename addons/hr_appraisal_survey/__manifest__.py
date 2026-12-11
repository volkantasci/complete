# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appraisal - Survey",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Appraisals",
    "summary": "Collect confidential 360-degree feedback surveys linked to employee appraisals",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["hr_appraisal", "survey"],
    "data": [
        "security/ir.access.csv",
        "data/appraisal_survey_data.xml",
        "wizard/appraisal_survey_wizard_views.xml",
        "views/appraisal_survey_views.xml",
        "views/appraisal_survey_templates.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
