# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Accounting OCR",
    "summary": (
        "Digitize vendor bills and invoices with Complete AI Gateway OCR, Turkish VKN/TCKN/IBAN "
        "matching, KDV tax rate resolution, and batch PDF upload"
    ),
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["complete_ocr", "account"],
    "data": [
        "security/ir.access.csv",
        "views/res_config_settings_views.xml",
        "views/account_move_views.xml",
        "views/account_ocr_upload_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
}
