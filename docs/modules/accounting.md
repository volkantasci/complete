# Accounting modules

The modules on this page are ports of modules of the Odoo Community Association (OCA) to Odoo 20.0
Community. They live in `oca/` under their upstream names, with their authors and licences;
[oca/SOURCES.md](../../oca/SOURCES.md) gives the repository, branch and commit of each and what
was changed. What changed between 19.0 and 20.0 is in [oca-porting.md](../oca-porting.md).

Menu paths below start at the Invoicing app. With `account_usability` installed the app is named
Accounting, and the same paths start there.

## Ledgers and reports

- **account_financial_report**: general ledger, journal ledger, trial balance, open items, aged
  partner balance and VAT report, on screen (with links to the entries behind each amount), in
  PDF and in Excel. Invoicing > Reporting > OCA accounting reports.
- **account_tax_balance**: the base and tax amounts of each tax over a period, with the journal
  items behind them. Invoicing > Reporting > Taxes Balance > Open Taxes Balances.
- **mis_builder**: reports built from KPIs (rows) and periods (columns) over accounting data,
  budgets or other sources, such as a balance sheet or an income statement; preview with
  drill-down and notes on cells, PDF, Excel, dashboards. Invoicing > Reporting > MIS Reporting;
  templates and styles under Invoicing > Configuration > MIS Reporting.
- **mis_builder_budget**: budgets by KPI or by account for a period, usable as a column in MIS
  reports to compare actuals with the budget. Invoicing > Reporting > MIS Reporting > MIS Budgets.
- **date_range**: named date ranges (months, quarters, fiscal periods) that the report wizards
  offer as filters. Settings > Technical > Date ranges.
- **report_xlsx**, **report_xlsx_helper**: the Excel output of the reports above; no menu.

## Bank

- **account_statement_base**: the base of bank statements and statement lines that the other bank
  modules build on; adds buttons to open a statement's lines and journal items. No menu of its own.
- **account_reconcile_oca**: reconciling bank statement lines one by one, with the open items
  beside them, models, partial and manual reconciliation. From the bank journal on the
  Invoicing dashboard; reconciliation models under Invoicing > Configuration > Accounting.
- **account_statement_import_base**: remembers each imported transaction so that the same one is
  not imported twice. No menu.
- **account_statement_import_file**: imports bank statement files through a wizard. Invoicing >
  Accounting > Import a Statement File, or the import button of a bank journal on the dashboard.
- **account_statement_import_camt**: adds CAMT.053 and CAMT.054 files (also zipped) to that wizard.
- **account_statement_import_sheet_file**: imports TXT, CSV and XLSX statements through a column
  mapping. Mappings under Invoicing > Configuration > Accounting > Statement Sheet Mappings; a
  default mapping per journal in the journal's advanced settings.
- **currency_rate_update**: updates exchange rates every day from rate providers (the European
  Central Bank is built in), or on demand from the currencies' Action menu. Invoicing >
  Configuration > Accounting > Currency Rates Providers.

## Assets

- **account_asset_management**: fixed assets with profiles, linear or degressive depreciation
  boards, the depreciation entries, disposal and an Excel analysis. Invoicing > Assets; profiles
  under Invoicing > Configuration > Assets.

## Closing and controls

- **account_fiscal_year**: fiscal years with any start and end, also longer or shorter first
  years. Invoicing > Configuration > Accounting > Defined Fiscal Years.
- **account_fiscal_year_closing**: a wizard that writes the year's closing and opening entries
  from closing templates and checks for unbalanced entries. Invoicing > Accounting > Fiscal year
  closings; templates under Invoicing > Configuration > Fiscal Year Closing.
- **account_lock_date_update**: lets an accounting adviser set the sale, purchase, tax, global and
  irreversible lock dates in a small dialog. Invoicing > Accounting > Lock Dates.
- **account_journal_lock_date**: a lock date per journal, for everyone and for non-advisers, on
  the journal form and list, with a mass update in the journal list's Action menu. Invoicing >
  Configuration > Accounting > Journals.
- **account_move_template**: templates of recurring journal entries, with lines computed from
  inputs and formulas. Templates under Invoicing > Configuration > Accounting > Journal Entry
  Templates; Invoicing > Accounting > Create Entry from Template.
- **account_usability**: names the app Accounting and adds the accounting menus that Community
  hides (bank and cash statements, account tags), and the fiscal year and Anglo-Saxon settings.

## Payments

- **account_payment_mode**: payment modes on partners and invoices: the default way a supplier is
  paid or a customer pays, and which bank account the invoice shows. Invoicing > Configuration >
  Accounting > Payment Modes and Payment Methods.
- **account_payment_order**: payment orders for vendors and debit orders for customers, filled
  with the invoices due, with a printable order. Invoicing > Vendors > Payment Orders and
  Invoicing > Customers > Debit Orders.

## Receivables

- **partner_statement**: activity, outstanding and detailed activity statements of a customer or
  vendor, with aging, in PDF and Excel. In Contacts, select the partners and use the Action menu;
  defaults under Invoicing > Configuration > Settings.
- **account_credit_control**: dunning policies with levels; a run finds the overdue receivables
  and prepares letters or e-mails for each level. Invoicing > Credit Control; policies under
  Invoicing > Configuration > Credit Control.
