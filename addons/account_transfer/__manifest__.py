# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "license": "AGPL-3",
    "author": "Complete contributors",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "name": "Account Transfers",
    "depends": ["account_accountant"],
    "data": [
        "security/ir.access.csv",
        "data/cron.xml",
        "views/account_move_views.xml",
        "views/transfer_model_views.xml",
    ],
    "installable": True,
    "application": False,
}