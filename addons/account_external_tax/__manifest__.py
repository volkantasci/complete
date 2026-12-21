# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "3rd Party Tax Calculation",
    "summary": (
        "Abstract external tax provider interface for draft invoices, "
        "portal and payment links"
    ),
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account", "payment"],
    "data": ["views/account_move_views.xml"],
    "installable": True,
    "application": False,
}
