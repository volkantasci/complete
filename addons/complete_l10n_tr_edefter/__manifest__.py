# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Türkiye - e-Defter (XBRL-GL)",
    "summary": (
        "Generate GİB XBRL-GL e-Defter XML packages (Yevmiye, Kebir, Berat, Defter Raporu) "
        "with offline XSD and Schematron validation"
    ),
    "version": "20.0.1.0.0",
    "category": "Accounting/Localizations",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["l10n_tr", "complete_l10n_tr_books"],
    "data": [
        "security/ir.access.csv",
        "views/res_config_settings_views.xml",
        "views/account_move_views.xml",
        "views/edefter_views.xml",
        "report/edefter_report.xml",
    ],
    "installable": True,
    "application": False,
}
