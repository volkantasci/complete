# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Türkiye - Tax Declarations (e-Beyanname)",
    "summary": (
        "KDV-1, KDV-2, MUHSGK withholding, and Stamp Tax declarations "
        "with GİB e-Beyanname BDP XML export and XSD validation"
    ),
    "version": "20.0.1.0.0",
    "category": "Accounting/Localizations",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["account", "l10n_tr"],
    "data": [
        "security/ir.access.csv",
        "views/declaration_views.xml",
        "views/res_config_settings_views.xml",
        "views/account_tax_views.xml",
        "report/declaration_report.xml",
    ],
    "installable": True,
    "application": False,
}
