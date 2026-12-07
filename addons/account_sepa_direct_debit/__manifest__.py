# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "SEPA Direct Debit",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "SEPA Direct Debit mandates (CORE/B2B) and ISO 20022 pain.008 XML batches",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["account_batch_payment", "account_direct_debit", "mail"],
    "data": [
        "data/payment_method_data.xml",
        "data/mail_template_data.xml",
        "report/sepa_mandate_report.xml",
        "views/res_config_settings_views.xml",
        "views/account_journal_views.xml",
        "views/account_journal_dashboard_views.xml",
        "views/direct_debit_mandate_views.xml",
        "views/account_payment_views.xml",
        "views/batch_payment_views.xml",
    ],
    "installable": True,
    "application": False,
}
