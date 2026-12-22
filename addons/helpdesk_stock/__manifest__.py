# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Stock",
    "summary": "Create product returns and replacement deliveries from helpdesk tickets",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk_sale", "sale_stock"],
    "auto_install": False,
    "application": False,
    "installable": True,
    "data": [
        "security/ir.access.csv",
        "data/helpdesk_stock_data.xml",
        "views/helpdesk_stock_views.xml",
    ],
}
