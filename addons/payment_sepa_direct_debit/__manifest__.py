# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Payment Provider: SEPA Direct Debit",
    "version": "20.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "summary": "Online SEPA Direct Debit checkout with inline IBAN mandates and token reuse",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "account_sepa_direct_debit",
        "account_payment",
        "payment_custom",
        "portal",
    ],
    "data": [
        "views/inline_form.xml",
        "data/account_payment_method_data.xml",
        "data/payment_provider_data.xml",
        "data/payment_method_data.xml",
        "data/mail_template_data.xml",
        "data/cron_data.xml",
        "views/payment_provider_views.xml",
        "views/payment_token_views.xml",
        "views/direct_debit_mandate_views.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "payment_sepa_direct_debit/static/src/interactions/payment_form.js",
            "payment_sepa_direct_debit/static/src/scss/sdd_checkout.scss",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
