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

## Türkiye

Three modules of our own make the books above Turkish. They need `l10n_tr` (the uniform chart,
Tekdüzen Hesap Planı) and follow the General Communiqué on Accounting System Application (MSUGT)
and the Tax Procedure Law (VUK). Each has a design page under [l10n_tr/](l10n_tr/), with the
choices it makes and the questions it leaves to an accountant. The screens are under
[assets/l10n_tr/](../assets/l10n_tr/), light and dark.

- **complete_l10n_tr_statements**: the detailed balance sheet (Ayrıntılı Bilanço) and the
  detailed income statement (Ayrıntılı Gelir Tablosu) in the communiqué's order, headings and
  numbering, as `mis_builder` templates. Lines take their accounts by three-digit code prefix, so
  a company's own sub-accounts count; contra accounts (-) reduce their group, and accounts such
  as banks, customers and suppliers go to the side their balance falls on. A dialog asks for the
  company and the end date and shows the previous period (by default the previous year end for
  the balance sheet, the same span of the previous year for the income statement) beside the
  current one, on the screen, in PDF or in Excel. Invoicing > Reporting > Financial Statements
  (Türkiye) > Balance Sheet or Income Statement.
  [Design](l10n_tr/complete_l10n_tr_statements.md).
- **complete_l10n_tr_closing**: the year-end entries as a Türkiye template of
  `account_fiscal_year_closing`, in six steps: reflection of the class 7 cost accounts (7/A), the
  income statement accounts closed to 690, the tax provision (691 against 370) and the net result
  to 692, the transfer to 590 or 591, the closing entry (kapanış kaydı) and the opening entry
  (açılış kaydı) of the next year. Each step makes a draft entry that an accounting administrator
  reviews and posts, and can be reversed; a step refuses to run before the earlier ones. Invoicing
  > Accounting > Year-end Closing (Türkiye); the reflection rules under Invoicing > Configuration
  > Fiscal Year Closing > Cost Reflection Rules (7/A).
  [Design](l10n_tr/complete_l10n_tr_closing.md).
- **complete_l10n_tr_books**: the legal books: the journal (Yevmiye Defteri) with the entry
  number (madde no) of each entry for the fiscal year and page totals carried forward (nakli
  yekün), the general ledger (Defter-i Kebir) with each line's entry number, and the trial
  balance (Mizan) with total debit, total credit, debit balance and credit balance, at the
  three-digit level and in detail. The numbers are stored when the period is locked, and an entry
  into a stored period is refused; a branch is booked with its parent company. On the screen, in
  PDF or in Excel. Invoicing > Reporting > Turkish Legal Books > Journal, General Ledger or Trial
  Balance. [Design](l10n_tr/complete_l10n_tr_books.md).
