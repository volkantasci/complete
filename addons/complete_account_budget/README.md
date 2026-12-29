# Analytic Budgets and Purchase Commitments (Bütçe ve Taahhütler)

Original Complete module `complete_account_budget`: analytic-account budgets with a
revision workflow, achieved actuals from posted analytic lines and committed amounts
from confirmed purchase orders. It is **not** an Enterprise parity clone and does not
replace the existing OCA `mis_builder_budget` (MIS-report budgets by KPI/GL account) or
Complete `account_reports` Financial Budgets (`account.report.budget`).

## What ships

| Surface | Where | What it does |
|---|---|---|
| Analytic budget | Invoicing/Accounting > Budgets > **Analytic Budgets** | Header (name, analytic plan, analytic accounts/scope, company, date range, note, state) and lines (analytic account, planned amount, note). |
| Workflow | Budget form buttons | draft -> **Open**; **Revise** copies the lines into a new draft and marks the original Revised; open -> **Done**; open/revised -> **Cancel** then **Reset to Draft**. Open or done budgets cannot be edited or deleted; a budget already revised cannot be revised again. |
| Achieved | Budget/line `achieved_amount` | Sum of `account.analytic.line.amount` for the account inside the budget date range and company, only when the linked journal item is posted (`move_line_id.parent_state = 'posted'`) or the line is a manual analytic line with no move line. |
| Committed | Budget/line `committed_amount` | Signed sum of confirmed (`state = purchase`) purchase order lines whose `analytic_distribution` contains the analytic account, dated by `date_approve`/`date_order` inside the budget range, converted to the budget currency. Sign follows the budget line planned direction: planned &lt; 0 -&gt; negative commitment (cost/savings plan), planned &gt;= 0 -&gt; positive commitment. |
| Over-budget | `is_above_budget` on budget, line, PO and PO line; `budget_commitment` on PO/PO line | Active when achieved + committed exceeds the planned amount in the planned direction (planned &gt; 0: total &gt; planned; planned &lt; 0: total &lt; planned; planned = 0: any non-zero total). PO/PO-line `budget_commitment` carries the signed commitment of matching budget lines. PO list views get a red `decoration-danger="is_above_budget"`; PO lines show commitment and flag. |
| PO smart button | Purchase order form button box | **Budget** stat button (`action_open_budget_report`) opens the Budget Report filtered to the PO analytic accounts; hidden when no budget matches. |
| Budget Report | Budgets > **Budget Report** (graph, pivot, list, form) | Stored rows per budget line with planned, achieved, committed, total, variance and above-budget flag, filterable and groupable by analytic account, plan and budget; **Refresh Budget Report** menu/action rebuilds rows for the current companies. |

## Dependencies and engine reuse

`account`, `analytic`, `purchase`, `mail`. The module reuses the CE analytic
distribution mixin on `purchase.order.line`, CE `account.analytic.line` posting
semantics, and CE `purchase.order` states/date_approve; it does not duplicate any
budget engine. `mis_builder_budget` and `account.report.budget` are left untouched.

## Formulas

- `achieved = SUM(account.analytic.line.amount)` for the line analytic account, company and date range, with `move_line_id.parent_state = 'posted'` or `move_line_id IS NULL`.
- `committed = direction_sign * SUM(po_line.price_subtotal * pct / 100)` for confirmed PO lines with the analytic account in `analytic_distribution`, PO date inside range, currency converted to budget currency; `direction_sign = -1` when the budget line `planned_amount &lt; 0`, else `+1`. A cost/savings plan (`planned = -1000`) therefore gets negative committed (`-600` for a confirmed PO 600) and negative achieved from posted expenses (`-300`), total `-900`.
- `total = achieved + committed`; `variance = planned - total`; `is_above_budget` when total exceeds planned in the planned direction.
- **Positive planned cost budget caveat:** posted expense moves produce negative analytic amounts in Odoo (signed analytics, same as CE and `account.report.budget`), so with a positive plan (e.g. `planned = +1000`) an expense actual of `-300` reduces `achieved` to `-300` and makes the total `-300`; a positive expense budget will not be flagged by achieved actuals. Plan cost/savings budgets with negative amounts if actuals should drive the over-budget flag; commitment-driven over-budget flagging works with positive plans (a confirmed PO adds positive committed to `+1000`).

## Views and security

- Menus: Invoicing/Accounting > **Budgets** > Analytic Budgets, Budget Report, Refresh Budget Report for `account.group_account_readonly` and `account.group_account_invoice`.
- Budget, line and report access in `security/ir.access.csv`: managers `crud`; invoicing and readonly read-only; company restriction `[('company_id', 'in', company_ids)]` (CE `ir.access` rules).
- PO/PO line commitments need no new access rights; they inherit `purchase.order` access.

## Limitations / next

- Achieved and committed are computed from stored budget lines and recomputed on demand (no SQL materialization); the Budget Report rows are a stored snapshot refreshed manually via **Refresh Budget Report**, so call it after posting new analytic lines, confirming/cancelling POs or revising budgets.
- `is_above_budget` on PO/PO lines reads matching budget lines in `open`/`done`/`revised` state; draft or cancelled budgets do not flag POs.
- Revisions are single-step per budget (a budget may be revised once; revise the latest revision to continue).
- No multi-currency budget planning (budget is in company currency; commitments are converted at the PO date).
- Multi-company: budgets are company-scoped; `company_ids` rule restricts records per allowed companies.

## Tests

`make test MODULES=complete_account_budget` — 13 tests on a fresh database: workflow
guards, revision copy, achieved from posted analytic lines, committed from confirmed
POs, over-budget flip, report refresh/read_group, access groups and report/menu,
PO budget button, duplicate/date validation, negative-plan signed commitment.