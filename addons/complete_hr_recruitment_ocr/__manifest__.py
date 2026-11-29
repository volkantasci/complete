# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Recruitment CV OCR",
    "summary": (
        "Parse candidate CVs and resumes on Odoo Community hr_recruitment "
        "via Complete AI Gateway OCR"
    ),
    "version": "20.0.1.0.0",
    "category": "Human Resources/Recruitment",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["complete_ocr", "hr_recruitment"],
    "data": [
        "views/hr_applicant_views.xml",
    ],
    "installable": True,
    "application": False,
}
