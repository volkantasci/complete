# Analytic budgets and purchase commitments (Bütçe ve Taahhütler)

Original Complete module `complete_account_budget`: analytic-account budgets with a
revision workflow, achieved actuals from posted analytic lines and committed amounts
from confirmed purchase orders. It is not an Enterprise parity slice; no Enterprise
code or text was used.

## Purpose

Owner R2 gap: budgets could only be planned by MIS report KPI/GL account
(`mis_builder_budget`) or as financial report budgets (`account.report.budget`); an
accountant could not budget by analytic account/project, compare planned vs achieved
vs purchase commitments, or get over-budget warnings on RFQs/POs. This module adds
exactly that thin layer on CE analytic-distribution and purchase engines.

## What already exists vs what this module adds

- OCA `mis_builder_budget`: MIS-report budgets by KPI and by GL account, used as columns in MIS reports. Left untouched.
- Complete `account_reports` Financial Budgets: `account.report.budget` / `account.report.budget.item` per GL account and date, shown as budget columns in financial reports. Left untouched.
- CE `analytic`: `account.analytic.plan`, `account.analytic.account`, `account.analytic.line` (created from posted journal items through the analytic distribution mixin), and `account.move.line` / `purchase.order.line` analytic distribution.
- **Missing before this module:** analytic-plan budget header/lines with revision workflow; achieved actual from posted analytic lines; purchase commitment and `is_above_budget` on PO and PO lines; Budget Report list/pivot/graph and a Budget menu; PO -> Budget Report shortcut.

## Deliverables

| Surface | Model / XML id | Behaviour |
|---|---|---|
| Budget header | `complete.account.budget` (`account_budget_view_form`) | name, reference, analytic plan (root plan), analytic accounts (scope; empty = all plan accounts for company), company, date from/to, state draft/open/revised/done/cancel, revision_of/revised_budget_ids, note; editable only in draft/cancel; deletable only when not open/done. |
| Budget lines | `complete.account.budget.line` | analytic account (unique per budget), planned amount, note, achieved, committed, total, variance, is_above_budget. |
| Workflow | `action_open`, `action_revise`, `action_done`, `action_cancel`, `action_reset_draft` | Open requires lines and draft state; revise copies lines into a new draft linked by `revision_of_id` and moves original to `revised`; done from open; cancel from open/revised; reset from cancel. |
| Report | `complete.account.budget.report` (stored rows) / `action_account_budget_report` | graph, pivot, list, form over budget lines; group/filter by analytic account, plan, budget; refresh action rebuilds rows from open/revised/done budgets. |
| PO commitment | `purchase.order.budget_commitment`, `purchase.order.is_above_budget`, `purchase.order.has_budget`; `purchase.order.line.budget_commitment`, `is_above_budget` | Confirmed PO lines with matching analytic distribution and PO date inside the budget range contribute; the contribution is signed according to the matched budget line planned direction; over-budget flag when the matched budget line is above planned. |
| PO UI | `purchase_order_views.xml` | Budget stat button in the form button box (`action_open_budget_report`), Budget column on PO lines, red decoration on PO and PO-line lists. |
| Menu | `views/menus.xml` | Invoicing/Accounting > Budgets > Analytic Budgets, Budget Report, Refresh Budget Report. |

## Data model and formulas

- `achieved = SUM(account.analytic.line.amount)` filtered by company, budget date range, line analytic account, and `move_line_id.parent_state = 'posted'` or `move_line_id IS NULL` (manual analytic lines).
- `committed = direction_sign * SUM(price_subtotal * analytic_distribution[key] / 100)` per confirmed PO line whose distribution key contains the line analytic account; PO date `date_approve or date_order` inside the budget range; converted from PO currency to budget currency at that date; `direction_sign = -1` when the budget line `planned_amount < 0`, else `+1`.
- `total = achieved + committed`; `variance = planned - total`; direction-aware `is_above_budget` (planned > 0: total > planned; planned < 0: total < planned; planned = 0: any non-zero total).
- PO line `budget_commitment` = sum of its signed contributions to matching budget lines; PO `budget_commitment` = sum of lines; `has_budget` when any real line matches.
- **Signed analytics example:** for a cost/savings plan (`planned = -1000`), a posted expense analytic line of `-300` gives achieved `-300`, a confirmed PO 600 gives committed `-600`, total `-900` (not above budget); a second PO 500 gives committed `-1100`, total `-1400 < -1000`, so `is_above_budget` flips on budget, line and both POs; cancelling the POs clears it. Conversely, with a positive plan (`+1000`), posted expense analytic lines are negative and reduce achieved (`-300`), so a positive expense budget is not flagged by actuals; plan cost budgets negative when actuals should drive the flag, while commitment-driven flagging works with positive plans.

## Design decisions

- **Thin and ORM-first:** achieved and committed use `search` over the analytic line and PO tables; no custom SQL views. The Budget Report is a stored snapshot built from computed line indicators so list/pivot/graph work on standard CE aggregates.
- **No duplicate engine:** no new budget line/account tables; mis_builder_budget and account.report.budget untouched.
- **Company-scoped:** budgets, lines and report rows carry `company_id`; CE `ir.access` company-restricted rules are used instead of `ir.rule`.
- **PO state & date:** confirmed POs only (`state = 'purchase'`); the period date is approval date (fallback order date), matching the PO list `date_approve` filter.
- **Direction-aware committed and over-budget:** the committed contribution follows the budget line planned sign, so both achieved (CE signed analytic lines) and committed are signed consistently; negative planned amounts (savings/cost budgets) flag when total is more negative than planned.
- **Self-contained i18n:** Turkish terms for module, fields, buttons, menus, report and PO labels in `i18n/tr.po`.

## Limitations / next

- Computed indicators are recalculated on read; the report snapshot needs **Refresh Budget Report** after new posted analytic lines, PO confirmation/cancellation or budget revision.
- One revision per budget (chain by revising the revision).
- Budget planning in company currency only; commitment conversion uses the PO date.
- Positive-planned cost budgets do not over-budget on expense actuals because Odoo analytic lines for expenses are negative (signed analytics); use negative planned amounts for actual-driven cost/savings control, or rely on commitment-driven flagging with positive plans.
- No allocation across multiple budgets for the same analytic account (a PO line contributes to every matching budget); dashboards/spreadsheet integration left to existing report views.
- Fresh-DB `make test MODULES=complete_account_budget` is the verification path; the shared template DB is not the source of truth.

## TR terms

| English | Turkish |
|---|---|
| Analytic Budget | Analitik Bütçe |
| Budget Line | Bütçe Satırı |
| Planned Amount | Planlanan Tutar |
| Achieved | Gerçekleşen |
| Committed | Taahhüt Edilen |
| Variance | Fark |
| Above Budget | Bütçe Aşımı |
| Budget Report | Bütçe Raporu |
| Open / Revise / Done / Cancel / Reset to Draft | Aç / Revize Et / Tamamla / İptal Et / Taslağa Döndür |