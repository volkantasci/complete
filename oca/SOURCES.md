# Sources of the ported OCA modules

Each module in this folder is a copy of a module of the Odoo Community Association (OCA),
kept under its upstream name with its copyright and licence notices, its authors and its
`readme/` folder. The table gives where each copy comes from and what was changed in it.

| Module | OCA repository | Branch | Commit | Day | What changed |
|---|---|---|---|---|---|
| date_range | OCA/server-ux | 20.0 | fbcaea8fb59728fd780741465e7afeb293b875ab | 2026-11-25 | Nothing: already on 20.0 upstream. |
| report_xlsx | OCA/reporting-engine | 20.0 | 87527554c82d8c846c801d5969bca3afb04c3bae | 2026-11-25 | Nothing: already on 20.0 upstream. |
| report_xlsx_helper | OCA/reporting-engine | 20.0 | 87527554c82d8c846c801d5969bca3afb04c3bae | 2026-11-25 | Nothing: already on 20.0 upstream. |
| account_financial_report | OCA/account-financial-reporting | 19.0 | cb29a0138464ee2d0fb5cce410059b72b94a9e7d | 2026-11-25 | Access CSV and record rule merged into ir.access.csv; the trial balance hierarchy uses parent accounts (account.group is gone); report_file removed from report actions; report viewer patch moved to onIframeLoaded (Owl 3); `<>` domains to `!=`; QWeb t-call values passed as attributes; new test `test_render_html` renders every report's HTML; tests follow the framework (test_reports path, parent-account fixtures). |
| account_statement_base | OCA/account-reconcile | 19.0 | fa7be059a06dc87a2df84926b40183a77e409ece | 2026-11-25 | The "To check" filter uses review_state (the checked flag is gone in 20.0). |
| account_reconcile_oca | OCA/account-reconcile | 19.0 | fa7be059a06dc87a2df84926b40183a77e409ece | 2026-11-25 | Query and SQL API moves, _table_query to _table_sql, ir.access.csv, checked to review_state, acc_number to account_number, t-esc to t-out, JavaScript moved to Owl 3; tests: rate dates one day earlier, expect.step, WebSuite modules argument. |
| account_asset_management | OCA/account-financial-tools | 19.0 | 837651fa356c8499648bb70617ef6914a70830d6 | 2026-11-25 | Access CSV and record rules merged into ir.access.csv; nothing else. |
| account_tax_balance | OCA/account-financial-reporting | 20.0 | f8f25b2ad59940ac487eb89869109164e40416ff | 2026-11-25 | Nothing: already on 20.0 upstream. |
| account_fiscal_year | OCA/account-financial-tools | 19.0 | 837651fa356c8499648bb70617ef6914a70830d6 | 2026-11-25 | Access CSV and record rule merged into ir.access.csv; nothing else. |
| account_lock_date_update | OCA/account-financial-tools | 19.0 | 837651fa356c8499648bb70617ef6914a70830d6 | 2026-11-25 | Access CSV moved to ir.access.csv; nothing else (the 20.0 lock date fields are those of 19.0). |
| account_journal_lock_date | OCA/account-financial-tools | 19.0 | 837651fa356c8499648bb70617ef6914a70830d6 | 2026-11-25 | Access CSV moved to ir.access.csv; nothing else (account.move._check_fiscal_lock_dates is unchanged in 20.0). |
| account_move_template | OCA/account-financial-tools | 19.0 | 837651fa356c8499648bb70617ef6914a70830d6 | 2026-11-25 | Access CSV and multi-company record rule merged into ir.access.csv; nothing else. |
| account_usability | OCA/account-financial-tools | 20.0 | d696586a726f567f8bbe534df9bb5cd1f45f41ec | 2026-11-25 | Nothing: already on 20.0 upstream. The 20.0 copy no longer uses openupgradelib (19.0 used it only in its hook and migration scripts), so nothing is added to the image. |
| account_statement_import_base | OCA/bank-statement-import | 19.0 | 089d733764146073fd4afca64f071fdbabe777fc | 2026-11-25 | sanitize_account_number imported from res_partner_bank; acc_number to account_number. |
| account_statement_import_file | OCA/bank-statement-import | 19.0 | 089d733764146073fd4afca64f071fdbabe777fc | 2026-11-25 | ir.access.csv; sanitized_acc_number to sanitized_account_number; journal sources hook is _get_bank_statements_available_sources; the file is read as a BinaryValue (.content) and attached through raw (datas is gone); demo bank accounts lose bank_id (res.bank is gone); tests pass the file as a base64 string. |
| account_statement_import_camt | OCA/bank-statement-import | 19.0 | 089d733764146073fd4afca64f071fdbabe777fc | 2026-11-25 | Only the tests: account_number instead of acc_number, no bank_id (res.bank is gone), the file passed as a base64 string. |
| account_statement_import_sheet_file | OCA/bank-statement-import | 19.0 | 089d733764146073fd4afca64f071fdbabe777fc | 2026-11-25 | ir.access.csv; journal bank account acc_number to account_number; the test helper passes the file as a base64 string. Needs chardet and openpyxl (in the image). |
| account_credit_control | OCA/credit-control | 19.0 | 00765d99bc2235c77fe55590fb536c8f407a6d76 | 2026-11-25 | Access CSV and the six global record rules merged into ir.access.csv; report_file removed; the summary report passes `address` to web.external_layout as an attribute; tests: BaseCommon classes keep the class user (`_test_user_groups = None`), the emailer test puts its lines on the email channel (x2many links outside the field domain are refused), new test renders the summary report. |
| account_fiscal_year_closing | OCA/account-closing | 19.0 | bfdc7b0496fc6d07a113fd8788f281d63e4efc8a | 2026-11-25 | Access CSV and the two multi-company record rules merged into ir.access.csv; nothing else (no 20.0 branch content upstream). |
| currency_rate_update | OCA/currency | 19.0 | ec7e09510afd3d504604b83e38c9b07be6ec7aea | 2026-11-25 | Access CSV and the multi-company record rule merged into ir.access.csv; nothing else (no 20.0 branch content upstream). Its ECB tests fetch rates from the ECB web site. |
