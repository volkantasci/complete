# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Bank Statement OCR",
    "summary": (
        "Digitize bank statements with Complete AI Gateway OCR into draft bank statements "
        "and statement lines with partner matching, balance checks, and chatter audit notes"
    ),
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["complete_ocr", "complete_ai_gateway", "account", "account_statement_base"],
    "data": [
        "security/ir.access.csv",
        "views/account_bank_statement_views.xml",
        "views/account_bank_statement_line_views.xml",
        "views/bank_statement_ocr_upload_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
}
