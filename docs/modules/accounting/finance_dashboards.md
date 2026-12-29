# Finance dashboards (finans panoları)

Original Complete module `complete_spreadsheet_dashboard_finance`: three clean-room
seeded finance dashboards on the Odoo 20 Community Spreadsheet Dashboard framework.
It is not an Enterprise parity slice; no Enterprise dashboard data or text was used.

## Purpose
Give accountants out-of-the-box Finance dashboards covering the daily overview
(cash/bank, receivables, payables, revenue/expense), receivables and payables
follow-up, and VAT/cash position, on top of the existing dashboard viewer and
editor (`spreadsheet_dashboard`, `spreadsheet_dashboard_edition`,
`spreadsheet_edition_account`) and the CE accounting formulas
(`spreadsheet_account`). No Python models are added: the module is data only.

## What already exists vs what this module adds
Verified on the template database (`complete_tpl_tr`) and from CE source:
- CE `spreadsheet_dashboard_account` seeds **Invoicing** (Finance);
  `spreadsheet_dashboard_sale` seeds **Sales** and **Product**;
  `spreadsheet_dashboard_stock_account` seeds **Warehouse Metrics**;
  `spreadsheet_dashboard_hr_timesheet` **Project**; `spreadsheet_dashboard_pos_hr`
  **Point of Sale**; `spreadsheet_dashboard_sale_timesheet` **Timesheets**.
  All are published and present in the Finance/Sales/Logistics/Services sections.
- CE `spreadsheet` + `spreadsheet_account` provide the ODOO functions
  `ODOO.BALANCE`, `ODOO.CREDIT`, `ODOO.DEBIT`, `ODOO.ACCOUNT.GROUP`,
  `ODOO.RESIDUAL`, `ODOO.PARTNER.BALANCE`, `ODOO.BALANCE.TAG`,
  `ODOO.FISCALYEAR.START/END` and the fiscal-year metadata consumed by the
  dashboard loader.
- Complete `spreadsheet_dashboard_edition` adds dashboard editing, publish toggle,
  revisions and copy for managers (`spreadsheet_dashboard.group_dashboard_manager`).
- **Missing before this module:** finance overview (cash/bank + AR/AP +
  revenue/expense), receivables/payables open-item boards and a VAT/cash board.
  Manufacturing/WIP, Purchase & Vendor commitments and Operation Analysis are
  also absent but are **not** delivered here (they need purchase/manufacturing
  groups and stock/mrp report models; see Limitations and Next).

## Deliverables
| Dashboard | Section | Visible to | Contents |
|---|---|---|---|
| Finance Overview | Finance | `account.group_account_readonly` + `account.group_account_invoice` | 5 scorecards (Cash and Bank, Receivables, Payables, Revenue, Expenses with net-result baseline), list of open invoices and bills, pivot Balance by Account |
| Receivables and Payables | Finance | same | 3 scorecards (Open Receivables, Open Payables, Net Open Position), open customer invoices list, open vendor bills list, pivot Open Balance by Partner |
| VAT and Cash | Finance | same | 4 scorecards (Cash and Bank, Tax Receivable, Tax Payable, Net VAT Position), list of cash/bank journal items, pivot Cash and Tax Accounts |

All three are `is_published = True`, have no company restriction, no
`allowed_user_ids` restriction and no `main_data_model_ids`/sample file.

## Seed and data structure
- `data/dashboards.xml`: three `spreadsheet.dashboard` records with external ids
  `complete_spreadsheet_dashboard_finance.dashboard_finance_overview`,
  `...dashboard_receivables_payables` and `...dashboard_vat_cash`; each embeds its
  workbook bytes from `data/files/<name>_dashboard.json` and links to
  `spreadsheet_dashboard.spreadsheet_dashboard_group_finance` (CE).
- Workbook JSON (`version` `19.3.10`, the current o_spreadsheet export format):
  `sheets` (first sheet `Dashboard` with id `dashboard_sheet_id`, a `Controls`
  sheet with formula cells, pivot/list sheets), `styles`/`formats`,
  `globalFilters` (`Period` date filter defaulting to `this_year`; the first
  dashboard also has a `Partner` relation filter), `pivots` (ODOO pivots over
  `account.move.line`), `lists` (ODOO lists over `account.move` and
  `account.move.line`, with an `actionXmlId` for opening records) and
  `odooLinkReferences`.
- Formulas: all on the `Controls` sheet, e.g.
  `=ODOO.BALANCE(ODOO.ACCOUNT.GROUP("asset_receivable"),$B$1)`,
  `=-ODOO.BALANCE(ODOO.ACCOUNT.GROUP("liability_payable"),$B$1)`,
  `=ODOO.RESIDUAL(ODOO.ACCOUNT.GROUP("asset_receivable"),$B$1)`,
  `=ODOO.DEBIT(ODOO.ACCOUNT.GROUP("asset_cash"),$B$1)`,
  `=ODOO.CREDIT(ODOO.ACCOUNT.GROUP("asset_cash"),$B$1)`, with
  `B1 =YEAR(ODOO.FISCALYEAR.START(TODAY()))` for the current fiscal year. Scorecards
  read `Controls!Bx`. Tax rows in VAT and Cash use explicit chart prefixes
  `131,132,191` / `251,252,360,391`.
- Visibility is enforced by CE `spreadsheet.dashboard` record rules
  (`group_ids in user.all_group_ids`, or `allowed_user_ids`); the tests cover
  members of both finance groups and a user without them.

## Design decisions
- **Group-based controls, not hard-coded account codes**, for Cash/Bank, AR/AP,
  Revenue and Expenses: `ODOO.ACCOUNT.GROUP("asset_cash")` and friends resolve to
  whatever chart is installed, so the boards work on the Turkish uniform chart and
  on the generic chart used by the test database.
- **Pivots over `account.move.line`** grouped by account or partner, and **lists over
  `account.move`** for open invoices/bills, because `account.invoice.report`
  requires specific installed modules/views and is not part of the base account
  model set. Every pivot/list model and field is checked by the tests.
- **No sample file** (`sample_dashboard_file_path` unset): the dashboards always
  show the company's real data; an empty company shows zeros, not a fabricated sample.
- **Fiscal-year based controls** use `ODOO.FISCALYEAR.START(TODAY())` so a
  non-calendar fiscal year works; "as of today" controls use `TODAY()` as the date
  argument of `ODOO.RESIDUAL`.
- **noupdate=False**: module upgrade refreshes the seeded workbooks while keeping
  xml ids; user copies and edits on separate dashboards are untouched.

## Limitations / next
- Only three dashboards ship. **Purchasing/Vendor commitments (PO-based) and
  Manufacturing/WIP/cost** are not included: they require purchase/mrp report
  models and groups (`purchase.order`, `mrp.report`) that are not guaranteed in a
  finance-only install; a follow-up module depending on `purchase`/`mrp_account`
  can add them with the same seed pattern.
- Formula and schema dependency: the JSON targets workbook version `19.3.10` and
  the `ODOO.*` function names of Odoo 20 CE `spreadsheet_account` (for example
  `ODOO.RESIDUAL`, `ODOO.DEBIT`, `ODOO.CREDIT`). A future Odoo version changing
  these signatures/schema needs a workbook migration; the module tests validate
  function names, account types, pivot/list ids and referenced models/fields.
- Tax controls are prefix-based for the Turkish uniform chart; on other charts
  they return 0 while group-based controls remain valid.
- Browser smoke: headless Chrome tests open Finance Overview in the dashboard
  editor and open the Dashboards viewer, click Finance Overview in the Finance
  section and assert the grid and scorecards render without an error dialog.
  The JSON structure and every referenced model/field/action xml id are also
  validated by the Python/HTTP tests.
- The workbooks use a spreadsheet locale of en_US with English source strings and
  `i18n/tr.po` for Turkish labels.

## Tests
`python -m tools.dev_runner test-fast complete_spreadsheet_dashboard_finance`
covers 12 tests: seed records/groups/publishing, visibility per account group,
workbook structure/formula/field validation, pivot/list field validity, idempotent
XML reload with external ids, serialized payload and actions, publish toggle and
copy with `spreadsheet_dashboard_edition`, HTTP dashboard endpoints, and real
posted-invoice accounting formula checks (balance, residual, debit/credit, account
groups, fiscal year, partner balance).
