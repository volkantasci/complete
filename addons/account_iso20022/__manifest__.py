# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "license": "AGPL-3",
    "author": "Complete contributors",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "name": "SEPA Credit Transfer / ISO20022",
    "depends": ["account_batch_payment"],
    "post_init_hook": "init_initiating_party_names",
    "data": [
        "data/account_iso20022.xml",
        "views/res_config_settings_views.xml",
        "views/account_journal_views.xml",
        "views/account_batch_payment_views.xml",
        "views/account_payment_views.xml",
        "views/res_partner_bank_views.xml",
    ],
    "installable": True,
    "application": False,
}