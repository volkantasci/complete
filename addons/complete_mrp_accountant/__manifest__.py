# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete MRP Accountant",
    "summary": (
        "Expose Manufacturing WIP accounts in Settings and add an Inventory Valuation "
        "settings shortcut to the valued stock locations (original Complete settings bridge)"
    ),
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["mrp_account", "stock_account", "account"],
    "data": [
        "views/res_config_settings_views.xml",
        "views/stock_location_views.xml",
        "wizard/mrp_wip_accounting_views.xml",
    ],
    "installable": True,
    "application": False,
}
