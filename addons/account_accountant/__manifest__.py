# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Accounting Bank Matching",
    "summary": "Bank Matching Kanban, List PDF Previewer, and Reconciliation Engine",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account", "mail", "account_fiscal_year"],
    "data": [
        "security/ir.access.csv",
        "data/account_accountant_data.xml",
        "wizard/bank_rec_wizards_views.xml",
        "views/account_journal_dashboard_views.xml",
        "views/account_bank_statement_line_views.xml",
        "views/account_move_views.xml",
        "views/account_reconcile_model_views.xml",
        "views/account_accountant_menus.xml",
    ],
    "demo": [
        "demo/account_accountant_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_accountant/static/src/scss/bank_rec.scss",
            "account_accountant/static/src/widgets/bank_rec_widgets.js",
            "account_accountant/static/src/widgets/bank_rec_widgets.xml",
            "account_accountant/static/src/widgets/product_label_invoice_lines.js",
            "account_accountant/static/src/bank_rec_dialog/bank_rec_edit_line_form.js",
            "account_accountant/static/src/bank_rec_dialog/reconcile_match_dialog.js",
            "account_accountant/static/src/bank_rec_dialog/reconcile_match_dialog.xml",
            "account_accountant/static/src/bank_rec_kanban/bank_rec_kanban_view.js",
            "account_accountant/static/src/bank_rec_kanban/bank_rec_kanban_view.xml",
            "account_accountant/static/src/bank_rec_list/bank_rec_list_view.js",
            "account_accountant/static/src/bank_rec_list/bank_rec_list_view.xml",
        ],
    },
    "installable": True,
    "application": False,
}
