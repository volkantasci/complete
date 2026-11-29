# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Expense Receipt OCR",
    "summary": (
        "Digitize employee expense receipts on Odoo Community hr_expense "
        "via Complete AI Gateway OCR"
    ),
    "version": "20.0.1.0.0",
    "category": "Human Resources/Expenses",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["complete_ocr", "hr_expense"],
    "data": [
        "views/hr_expense_views.xml",
    ],
    "installable": True,
    "application": False,
}
