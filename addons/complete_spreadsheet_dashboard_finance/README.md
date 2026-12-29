# Complete Finance Dashboards

Original Complete module that seeds three clean-room finance dashboards into the
existing Spreadsheet Dashboard framework (Finance section). It is not an Enterprise
parity module and copies no Enterprise dashboard data; the three workbooks are
authored here from the Odoo 20 Community spreadsheet and accounting formula APIs.

## What ships
Three published dashboards in the **Finance** dashboard section, visible to the
Auditor (`account.group_account_readonly`) and Invoicing
(`account.group_account_invoice`) groups:

| XML id | Name | Content |
|---|---|---|
| `dashboard_finance_overview` | Finance Overview | Scorecards: Cash and Bank, Receivables, Payables, Revenue, Expenses (net result baseline); list of open invoices and bills; pivot of Balance by Account. |
| `dashboard_receivables_payables` | Receivables and Payables | Scorecards: Open Receivables, Open Payables, Net Open Position; lists of open customer invoices and open vendor bills; pivot of Open Balance by Partner. |
| `dashboard_vat_cash` | VAT and Cash | Scorecards: Cash and Bank, Tax Receivable, Tax Payable, Net VAT Position; list of cash and bank journal items; pivot of Cash and Tax Accounts. |

Each workbook has a `Dashboard` sheet (`dashboard_sheet_id`) with scorecard
figures and data-view carousels, a `Controls` sheet with the `ODOO.BALANCE`,
`ODOO.CREDIT`, `ODOO.DEBIT`, `ODOO.RESIDUAL` and `ODOO.ACCOUNT.GROUP` formulas
(plus `ODOO.FISCALYEAR.START(TODAY())` for the current fiscal year), a pivot
sheet, and the list sheets referenced by the carousels.

## What already exists on a fresh database
Installing `accountant` together with the spreadsheet chain (`spreadsheet`,
`spreadsheet_account`, `spreadsheet_dashboard`, `spreadsheet_dashboard_edition`,
`spreadsheet_edition_account`) auto-installs the CE seeded dashboards:
**Invoicing** (Finance section), **Sales**, **Product**, **Point of Sale**,
**Warehouse Metrics**, **Project** and **Timesheets**. This module adds the finance
overview / AR-AP / VAT-cash dashboards those CE modules do not cover; it does not
modify or replace the CE dashboards. (Manufacturing/WIP, Purchase & Vendor
commitments, Operation Analysis and Benchmark dashboards are **not** shipped here;
see the design document for the proposed follow-up.)

## Dependencies and data structure
`spreadsheet_dashboard`, `spreadsheet_account` (CE). No Python models, views or
security files: everything is data in
`data/dashboards.xml` and `data/files/*_dashboard.json`.
`spreadsheet.dashboard.group_finance` comes from CE `spreadsheet_dashboard`.
`spreadsheet.dashboard` records are loaded as standard noupdate=False module data,
so upgrading the module refreshes the seeded content while keeping the same
external ids and record ids.

## Limitations
- Formula behavior depends on the installed `spreadsheet_account` version (ODOO
  function names like `ODOO.BALANCE`, `ODOO.ACCOUNT.GROUP`, `ODOO.RESIDUAL` and
  the `19.3.10` workbook schema). A future Odoo release that changes a formula
  signature or the JSON schema may need a workbook migration.
- Shipping is static: dashboards show the data of the company/fiscal year at open
  time; editing and copying use `spreadsheet_dashboard_edition`. Each dashboard
  row has no `main_data_model_ids` and no sample file, so the standard empty-data
  sample does not replace the seeded workbook.
- Tax rows in VAT and Cash match the Turkish uniform chart prefixes
  (`131,132,191` and `251,252,360,391`); on another chart they simply return 0,
  while the group-based controls keep working.
- The default `Period` global filter is `this_year`; the fixed controls use the
  current fiscal year of the user's company. A non-calendar fiscal year is
  supported by the `ODOO.FISCALYEAR.START` formula.
- Turkish labels are available through `i18n/tr.po` (module names, dashboard
  names, cell labels, figure titles, filter labels and list headers).

## Tests
```
python -m tools.dev_runner test-fast complete_spreadsheet_dashboard_finance
```
or `make test MODULES=complete_spreadsheet_dashboard_finance,spreadsheet_dashboard_edition,spreadsheet_dashboard,spreadsheet_account,accountant`.

## Provenance and design
- Design document: [docs/modules/accounting/finance_dashboards.md](../../docs/modules/accounting/finance_dashboards.md)
- Provenance: [provenance/complete_spreadsheet_dashboard_finance.yaml](../../provenance/complete_spreadsheet_dashboard_finance.yaml)
