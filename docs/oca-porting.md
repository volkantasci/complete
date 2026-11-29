# Porting OCA modules from 19.0 to 20.0

Ported OCA modules live in `oca/<module>/` under their upstream names; `oca/SOURCES.md` lists
where each copy comes from. This page collects what the first ports (the accounting spike of
2026-11-25) learned, so that later ports start from it.

## How to port one module

1. Look for a 20.0 branch upstream first; a module that is already there is copied unchanged.
2. Otherwise copy the module from its 19.0 branch at the head, keep every notice, the `readme/`
   folder, authors, licence and website, and set the version to `20.0.` plus the upstream's last
   three numbers.
3. Install it on a fresh database and run `--test-tags /<module>`. Change only what 20.0 needs.
4. Open every report and client action once in a browser: the module's own tests can pass while
   a QWeb report or a widget fails (see the t-call entry below).

## What 20.0 changed, with one example each

| Kind | Example |
|---|---|
| Access rights | `security/ir.model.access.csv` (`perm_read..perm_unlink` = `1,1,0,0`) and `ir.rule` records become one `security/ir.access.csv` with `id,name,model_id,group_id/id,operation,domain` (`...,ru,`); a record rule is a row without a group. A CSV row cannot carry the old `noupdate="1"`. |
| Model removed | `account.group` is gone: `account.group_id.complete_code` becomes `account.code_path`, groups come from `account.parent_ids` (account_financial_report). |
| Field renamed or removed | `account.move.checked` becomes `review_state` (`'reviewed'`, `'todo'`, `'anomaly'`); `res.partner.bank.acc_number` becomes `account_number`, `sanitized_acc_number` becomes `sanitized_account_number`; `ir.actions.report.report_file` is gone. |
| Module merged | `base_iban` is not in Community 20; IBAN handling is in `account` (`res_partner_bank.py`). Drop the dependency. |
| ORM and SQL API | `from odoo.tools import SQL, Query` becomes `from odoo.models import Query` with `Query(self, ...)`; `SQL.identifier(...).code` is gone; `pg_varchar()` is gone; `_table_query` (str) becomes `_table_sql` returning `SQL(...)`. |
| Domain operator | `('debit', '<>', 0)` becomes `('debit', '!=', 0)`. |
| Currency rates | A rate applies only to dates after its own date (`_get_rates` filters `name < date`); tests that date a rate on the day of use move it one day earlier. |
| QWeb t-call | A `<t t-set>` in the body of a `<t t-call>` no longer reaches the called template (the body is only slot `0`). Pass values as attributes: `<t t-call="x" account_or_group_item_object="account"/>`. Tests that do not render the report do not see it. |
| View arch | `t-esc` is refused in view arch: `<t t-esc="..."/>` becomes `<t t-out="..."/>`. |
| Icons | Font Awesome is not shipped and has no compatibility layer: every `fa` class renders nothing or a dash. A view's `icon="fa-bars"` becomes `icon="menu"`; `<i class="fa fa-trash-o"/>` becomes `<i class="oi" data-icon="delete"/>`. Valid names are in `web/tooling/icons/icons_wishlist.txt`; examples: `fa-gears` to `manufacturing`, `fa-cog` to `settings`, `fa-folder-open-o` to `folder_open`, `fa-times` to `close`, `fa-list` to `format_list_bulleted`, `fa-arrow-right` to `east`. |
| Owl 3 components | `static props` throws: `props = useProps({...})` with `t.string().optional()`; `defaultProps` is gone; `const {Component} = owl` becomes an import from `@odoo/owl`; `useState` becomes `proxy`; `useSubEnv` and `render` come from `@web/owl2/utils`; `useRef("root")` becomes `this.rootRef`; `this.render(true)` becomes `render(this, true)`. |
| Owl 3 templates | Bare names no longer resolve: `t-if="foreignCurrency"` becomes `t-if="this.foreignCurrency"`; xpaths into core templates follow (`//t[@list='this.model.root']`). |
| Web client API | `ReportAction` has no iframe ref: patch `onIframeLoaded(ev)`; `KanbanRecord.getRecordClasses()` becomes `getCardClasses()`; `Notebook.pages` is a signal (`this.pages()`); `BadgeSelectionField` is gone (`badges_many2one` with `canDeselect`). |
| JavaScript import path | `@mail/chatter/web_portal/chatter` becomes `@mail/chatter/web_portal_project/chatter`. |
| Python tests | `from odoo.tools import test_reports` becomes `from odoo.tests import reports as test_reports`; `WebSuite.test_unit_desktop(modules)` is a cross-module test and takes the module list. |
| JavaScript tests | `asyncStep` / `waitForSteps` from `web_test_helpers` become `expect.step` / `expect.waitForSteps`. |
| Model removed (`res.bank`) | Its fields live on `res.partner.bank`: `bank_name`, `bank_bic`, the address fields; `account.journal.bank_id` is gone and `bank_acc_number` becomes `bank_account_number`; `acc_type` becomes `account_type`; `sanitize_account_number` is imported from `base.models.res_partner_bank`. |
| Access row ids | An `ir.access.csv` row may not reuse another module's old access id that 20.0 removed (for example `base.access_res_partner_bank_group_partner_manager`): give the row an id of its own. |
| Binary fields | A Binary field holds a `BinaryValue`: writing `bytes` raises `TypeError`; write a base64 `str` or `BinaryBytes(raw)`, read `.content` instead of `base64.b64decode(...)`. `ir.attachment.datas` is gone: write `raw` with the bytes. A computed domain kept in a Binary field becomes `fields.Json`. |
| Copy of `name` | A Char field called `name` now copies with " (copy)", also on one2many children; where a name must stay an identifier (mis_builder KPIs), declare `copy=True` explicitly. |
| Relational write checks | Linking records outside a relational field's `domain` raises `ValueError: Cannot link inaccessible records`. Set the matching values first (for example the channel of credit control lines). |
| Renamed hooks and queries | `account.journal.__get_bank_statements_available_sources` becomes `_get_bank_statements_available_sources`; `account.invoice.report._select()` overrides become `_select_list(table)` additions. |
| safe_eval | `compile_codeobj` is imported from `odoo.tools.safe_eval.evaluation`. |
| QWeb reports | `t-esc` is also ignored in report templates, silently apart from a warning: use `t-out`. `web.external_layout` takes `address` as an attribute of the `t-call`, set before the call; a `t-set` before the call cannot use variables the layout defines itself (such as `company`). |
| Owl 3 forms and fields | `t-model` needs a signal (`signal(value, {type: t.string()})`, read as `this.x()`); a field widget's `props.value` is gone (`this.props.record.resId` on an `id` widget); a hand-built SearchModel needs the services WithSearch passes, among them `treeProcessor`. |
| Model update event | `RelationalModel.load()` sends no `update` on the model bus: code that waited for it after the first load acts on mount instead (account_reconcile_oca's line selection). |
| Unaffected earnings | The generic chart creates two `equity_unaffected` accounts (999999, 999998) and the one-per-company rule is gone; account_financial_report's general ledger and trial balance wizards refuse such a company. Charts with one, such as `l10n_tr`, are not affected. Open. |
| Tests as a plain user | Tests of `BaseCommon` classes run as a fresh user with only `base.group_user`; Community's own tests keep the class user with `_test_user_groups = None`, and so do the ports. |
| Browser tests | `browser_js`'s `ready` must return a primitive (`!!document.querySelector(...)`); the tour helper's click can stall after a report iframe reloads, where a native `element.click()` works. |
| QWeb `<t>` attributes | A `class` or `t-att-*` on a `<t>` is dropped (the log warns "unknown directives or unused attributes"): `<t class="page">` becomes `<div class="page">`, `<t t-att-style="style" t-out="x"/>` becomes a `<span>`. |
| QWeb `t-set` | `t-set` reads only `t-value`, `t-valuef` or its content; `t-eval` is ignored. `<t t-set="x" t-eval="None"/>` becomes `t-value="None"`. |
| Functions in report values | Plain Python helpers passed into report values (such as `formatLang`) are refused as "Unsafe function access" by safe_eval: use `t-options` widgets, e.g. `{'widget': 'monetary', 'display_currency': currency}`. |
| Review state | `account.move.review_state` is required, default `no_review`; it also takes `todo`, `reviewed`, `supervised`, `anomaly`. 19.0's `checked = False` is `review_state in ('todo', 'anomaly')`; posting by an accountant leaves `no_review`. |
| Shared JavaScript suites | `WebSuite` is a cross-module test: its methods receive the modules selected by `--test-tags` (all installed ones when none is named) and run their Hoot tests; `get_hoot_filters` is no longer called. |
| Access rows | A row of `ir.access.csv` without a group restricts (ANDed, like a 19.0 global rule); a row with a group grants (ORed over the user's groups). Rows carry no `noupdate`: local changes go through `ir.access.customize()`. |
| Charts with parent accounts | On `l10n_tr`, classes and groups are inactive parent accounts and ledger codes are padded to six digits; accounts that `chart_template` creates for journals have no parent unless the chart overrides `_get_account_parent_xmlid`. `account.code` is company-dependent: read it `with_company`. |
| Cache in tests | `env.clear()` is deprecated: use `env.invalidate_all()` or `env.transaction.clear()`. |
| Browser test logs | `browser_js` echoes its code into the log, so the error strings of its checks read like errors: put the checks in a tour in `web.assets_tests`. |

## Screens of the wave 1 ports

One main screen of each module ported in wave 1, as administrator of the Turkish demo company
(`l10n_tr`, `web_enterprise`, demo data), light and dark. `account_statement_import_base` has no
screen of its own.

| Screen | Light | Dark |
|---|---|---|
| account_tax_balance: the taxes balance of the current year | [light](assets/oca/10-tax-balance.png) | [dark](assets/oca/10-tax-balance-dark.png) |
| mis_builder: a sketch of a balance sheet and income statement on the uniform chart (see below) | [light](assets/oca/11-mis-builder.png) | [dark](assets/oca/11-mis-builder-dark.png) |
| mis_builder_budget: budgets by account | [light](assets/oca/12-mis-budget.png) | [dark](assets/oca/12-mis-budget-dark.png) |
| partner_statement: an outstanding statement of a Turkish customer | [light](assets/oca/13-partner-statement.png) | [dark](assets/oca/13-partner-statement-dark.png) |
| account_statement_import_file, _camt, _sheet_file: the import wizard and its formats | [light](assets/oca/20-statement-import.png) | [dark](assets/oca/20-statement-import-dark.png) |
| account_statement_import_sheet_file: the sheet mappings | [light](assets/oca/21-statement-sheet-mappings.png) | [dark](assets/oca/21-statement-sheet-mappings-dark.png) |
| account_payment_mode: payment modes | [light](assets/oca/30-payment-modes.png) | [dark](assets/oca/30-payment-modes-dark.png) |
| account_payment_order: payment orders | [light](assets/oca/31-payment-orders.png) | [dark](assets/oca/31-payment-orders-dark.png) |
| account_fiscal_year: fiscal years | [light](assets/oca/40-fiscal-years.png) | [dark](assets/oca/40-fiscal-years-dark.png) |
| account_lock_date_update: the lock dates dialog | [light](assets/oca/41-lock-dates.png) | [dark](assets/oca/41-lock-dates-dark.png) |
| account_journal_lock_date: journals with their lock dates | [light](assets/oca/42-journal-lock-dates.png) | [dark](assets/oca/42-journal-lock-dates-dark.png) |
| account_move_template: journal entry templates | [light](assets/oca/43-move-templates.png) | [dark](assets/oca/43-move-templates-dark.png) |
| account_usability: account tags, one of the menus it adds | [light](assets/oca/44-account-tags.png) | [dark](assets/oca/44-account-tags-dark.png) |
| account_fiscal_year_closing: closing templates | [light](assets/oca/45-fiscal-year-closing-templates.png) | [dark](assets/oca/45-fiscal-year-closing-templates-dark.png) |
| currency_rate_update: rate providers | [light](assets/oca/46-currency-rate-providers.png) | [dark](assets/oca/46-currency-rate-providers-dark.png) |
| account_credit_control: dunning policies | [light](assets/oca/50-credit-control-policies.png) | [dark](assets/oca/50-credit-control-policies-dark.png) |

The `mis_builder` report is a sketch made for the screen: Community's `mis_builder` has no demo
template. A Turkish balance sheet and income statement on the uniform chart (Tekdüzen Hesap
Planı, MSUGT) would need two templates: the balance sheet with the account classes 1 to 5 split
into the official groups and lines (10 liquid assets to 59 period result), with the contra
accounts (for example 103, 122, 257) shown as deductions and each account on the side its
balance falls; and the income statement with the groups 60 to 69 in the official order (gross
sales, deductions, cost of sales, operating expenses, other income and expenses, financing
costs, extraordinary items, period result, taxes). Both are KPI expressions on account code
prefixes, which mis_builder supports; the work is writing the line list and checking it
against a closed year.

## The spike's screens

As administrator of the Turkish demo company (`l10n_tr`, `web_enterprise`, demo data), light and
dark:

| Screen | Light | Dark | Under the theme |
|---|---|---|---|
| General ledger, current year | [light](assets/oca/01-general-ledger.png) | [dark](assets/oca/01-general-ledger-dark.png) | The report body stays a white page under the dark control panel. |
| Trial balance, current year | [light](assets/oca/02-trial-balance.png) | [dark](assets/oca/02-trial-balance-dark.png) | As the ledger; a print footer (time stamp, page mark) shows at the table's lower left; no total row (upstream design). |
| Bank reconciliation | [light](assets/oca/03-bank-reconcile.png) | [dark](assets/oca/03-bank-reconcile-dark.png) | "View move" keeps a light blue fill that glares in dark; the rest follows the theme. |
| Asset depreciation board | [light](assets/oca/04-asset-board.png) | [dark](assets/oca/04-asset-board-dark.png) | The "Journal Entries" and "Compute" icons showed as a dash in both schemes (Font Awesome names); they now use 20.0 names and show their icons (the screens predate the fix). |

## Known look points

Seen on the spike's screens and left as they are:

- The HTML report page (general ledger, trial balance and the other reports) stays white in the
  dark scheme.
- The print footer (time stamp, page mark) shows on the HTML report page.
- The "View move" button of the bank reconciliation keeps its light blue colour in the dark
  scheme.
