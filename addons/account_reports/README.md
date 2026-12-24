# Accounting Reports (`account_reports`)

Clean-room Odoo 20.0 AGPL-3 dynamic financial reporting, Tax Returns, and Audit Working Files engine built atop Community `account`'s report schema.

## Key Capabilities

- Interactive `account_report` OWL workspace with centered sheet framing, dark mode, compact mobile filter drawer, lazy fold/unfold with offset pagination, live client-side search with ancestor/descendant retention, horizontal split mode, clickable audited cell drill-downs, slide-out chatter annotations compiled into numbered PDF footnotes, and inline editing for editable external values and financial budget targets.
- Cached report snapshots keyed by report, date scope, company and expression set, with per-company context, fiscal-year aligned timeline snapshots, synchronous invalidation on posted moves and lock-date changes, uniqueness/duplicate cleanup and scheduled creation.
- Deferred revenue/expense reports show deductible-portion balances, generated/skipped deferrals and untracked journal-item warnings linked to the affected journal items; default deferred-account rows carry a dismissible warning cell with a compact item action popover.
- Accrual Entries report and menu with a banner when active accrual entries already exist at the selected date and a link to those entries.
- Partner Tax ID groups in the contact list show a primary **Set as main** action on duplicate parentless rows; the action requires a Tax ID and reparents the duplicate partners under the selected main partner.
- Retained Earnings account type support across Balance Sheet/Profit and Loss/Rolled-up earnings, Trial Balance CTA audit context, intercompany comparison and statutory allocation checks.
- All 8 expression evaluation engines (`domain`, `tax_tags`, `account_codes`, `aggregation` incl. conditional & cross-report subformulas, `external`, `custom`, `text`, `reference`) across all 6 fiscal-year-aware date scopes.
- Period comparisons (Previous Period, Same Period Last Year, Custom Dates, Ascending/Descending order, Percentage/Amount growth display), common-size line comparison (`Percentage of`), Horizontal Groups, Financial Budgets, Tax Units, Rounding Units, Analytic groupby, and multi-company currency translation (`current` and `cta`).
- Built-in reports: Balance Sheet, Profit and Loss, Indirect & Direct Cash Flow Statements, Executive Summary, General Ledger (incl. CSV export), Trial Balance, Journal Audit (incl. tax summaries), Partner Ledger, Customer Statement, Open Items, Aged Receivable, Aged Payable, Generic Tax Report (+ Account > Tax and Tax > Account variants), Unrealized Currency Gains/Losses (+ Adjustment Entry wizard), Deferred Revenues, Deferred Expenses, Bank Reconciliation Summary, EC Sales List, Interco Comparison, and Annual Statements.
- Tax Returns lifecycle (`New -> Reviewed -> Submitted -> Paid` plus Manager Reset) with automated checks, balanced Tax Closing Entries, carryover external values, and Audit Working Files with cycle-grouped check cards and Balances review list.
- Styled A4 QWeb PDF (portrait/landscape auto-fit) and `xlsxwriter` XLSX exports via `POST /account_reports` plus statement download bundling via `GET /account_reports/download_attachments/<attachments>`.

## Screenshots

- ![Balance Sheet](../../docs/assets/account_reports/01-balance-sheet.png)
- ![Balance Sheet with Period Comparison](../../docs/assets/account_reports/02-balance-sheet-comparison.png)
- ![Balance Sheet Horizontal Split](../../docs/assets/account_reports/03-balance-sheet-split.png)
- ![Profit and Loss with Financial Budgets](../../docs/assets/account_reports/04-profit-and-loss-budgets.png)
- ![Cash Flow Statement (Indirect)](../../docs/assets/account_reports/05-cash-flow-indirect.png)
- ![Executive Summary](../../docs/assets/account_reports/06-executive-summary.png)
- ![General Ledger with Chatter Annotation Panel](../../docs/assets/account_reports/07-general-ledger-chatter.png)
- ![Trial Balance](../../docs/assets/account_reports/08-trial-balance.png)
- ![Aged Receivable](../../docs/assets/account_reports/09-aged-receivable.png)
- ![Generic Tax Report](../../docs/assets/account_reports/10-tax-report.png)
- ![Tax Returns Kanban](../../docs/assets/account_reports/11-tax-returns-kanban.png)
- ![Audit Working Files](../../docs/assets/account_reports/12-audit-working-files.png)
- ![Audit Working File Checks by Cycle](../../docs/assets/account_reports/13-audit-checks-cycles.png)
- ![Audit Balances List](../../docs/assets/account_reports/14-audit-balances.png)
- ![Balance Sheet (Dark Mode)](../../docs/assets/account_reports/15-balance-sheet-dark.png)
- ![Balance Sheet (Mobile)](../../docs/assets/account_reports/16-balance-sheet-mobile.png)
- ![Generic Tax Report (Mobile)](../../docs/assets/account_reports/17-tax-report-mobile.png)
- ![Deferred Account Warning Cell](../../docs/assets/account_reports/18-deferred-account-warning.png)
- ![Deferral Warning Popover](../../docs/assets/account_reports/19-deferral-warning-popover.png)
- ![Deferred Expense Warning Strip](../../docs/assets/account_reports/20-deferred-expense-warning.png)
- ![Tax Returns Empty State](../../docs/assets/account_reports/21-tax-returns-empty.png)
- ![Working Files Empty State](../../docs/assets/account_reports/22-working-files-empty.png)
- ![Deferred Account Warning Cell (Mobile)](../../docs/assets/account_reports/18-deferred-account-warning-mobile.png)
- ![Deferral Warning Popover (Mobile)](../../docs/assets/account_reports/19-deferral-warning-popover-mobile.png)
- ![Deferred Expense Warning Strip (Mobile)](../../docs/assets/account_reports/20-deferred-expense-warning-mobile.png)
- ![Tax Returns Empty State (Mobile)](../../docs/assets/account_reports/21-tax-returns-empty-mobile.png)
- ![Working Files Empty State (Mobile)](../../docs/assets/account_reports/22-working-files-empty-mobile.png)
- ![Partner Set as Main](../../docs/assets/account_reports/23-partner-set-as-main.png)

## License

`AGPL-3.0-only`
