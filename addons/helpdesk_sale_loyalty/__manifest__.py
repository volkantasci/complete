# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Sale Loyalty",
    "summary": "Issue promotional coupons and gift cards from helpdesk tickets",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk_sale", "sale_loyalty"],
    "auto_install": False,
    "application": False,
    "installable": True,
    "data": [
        "security/ir.access.csv",
        "views/helpdesk_sale_loyalty_views.xml",
    ],
}
