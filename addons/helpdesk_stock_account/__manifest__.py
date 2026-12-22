# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Stock Account",
    "summary": "Product and lot filtering plus delivered-quantity adjustment on helpdesk refunds",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk_stock", "helpdesk_account"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "views/helpdesk_stock_account_views.xml",
    ],
}
