# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Türkiye - e-Irsaliye Receipt Response",
    "summary": "Unit-count quality checks and Nilvera GİB e-Dispatch receipt responses",
    "version": "20.0.1.0.0",
    "category": "Accounting/Localizations",
    "countries": ["tr"],
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["l10n_tr_nilvera_edispatch", "quality_control"],
    "data": [
        "security/ir.access.csv",
        "data/quality_data.xml",
        "data/ir_cron_data.xml",
        "views/quality_views.xml",
        "views/stock_picking_views.xml",
        "wizard/quality_check_wizard_views.xml",
    ],
    "auto_install": True,
    "installable": True,
    "application": False,
}
