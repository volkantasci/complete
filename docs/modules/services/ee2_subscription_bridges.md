# EE-2 subscription/rental bridges — `project_sale_subscription` + `website_sale_renting_planning`

Clean-room AGPL-3.0-only auto-install bridges bringing two Enterprise subscription/rental
integrations to Complete. Each module depends only on Complete/CE modules and was built
from public Odoo 20 documentation, public CE source and the local Complete worktree; no
Enterprise code or private spec was read.

## 1. `project_sale_subscription` — projects and analytic accounts with subscriptions

**Public evidence**
- Odoo 20 'Sales Subscriptions' documentation describes recurring plans on sales orders;
  the Enterprise `project_sale_subscription` module is publicly listed as declaring
  `account.analytic.account.subscription_count` (Odoo change explorer / module registry
  metadata for the 20.0 Enterprise addons).
- Public CE `project` module: `project.project.account_id` (analytic account) and
  `account.analytic.account.project_ids` / `project_count`; `sale_project` gives
  `sale.order.project_id` and `project_ids`.
- Public Complete `sale_subscription`: `sale.order.is_subscription`, `plan_id`,
  `subscription_state`, and `sale.order.line.analytic_distribution` from `account`.

**Design**
- `account.analytic.account.subscription_count` (computed) counts subscription orders whose
  `project_id` is a project of the analytic account or whose lines carry the account in the
  analytic distribution.
- `project.project.subscription_count` counts subscriptions linked to the project itself or
  to its analytic account (through a project sharing that account or an analytic line).
- Smart buttons: a `Subscriptions` stat button on the project form and on the analytic
  account form (hidden when zero) opens the subscription list filtered by the same domain.
- `sale.order.action_view_project_subscriptions` is exposed on subscription orders that have
  a project; `sale.order._compute_project_ids` extends `sale_project`'s computation so a
  subscription order assigned to a project also reports that project.
- View-only additions use xpath on `project.edit_project`, the analytic account form and
  `sale.view_order_form`; no hooks.

**Interpretation / limitations**
- The public evidence for `project_sale_subscription` is the declared `subscription_count`
  field on the analytic account; the project button and the order-side action are this
  bridge's defensible extensions, documented as such rather than claimed as Enterprise
  behaviour. The link is derived (project -> analytic account -> subscription lines); no
  new database relation is added, so existing subscriptions are picked up without data
  migration.
- Analytic distribution matching is exact-JSON via the `analytic_distribution` keys.
  When a single account is used as a non-100% distribution it is still treated as linked.

**Verification**
- `tests/test_project_sale_subscription.py`: count on project and analytic account, action
  domain, plain (non-subscription) order not counted, analytic-distribution link, and the
  smart-button views present in the inherited arches.

## 2. `website_sale_renting_planning` — online rental orders and Planning shifts

**Public evidence**
- Public Odoo 20 'Rental' and 'Planning' documentation: rental products define pickup/
  return periods and rental orders carry `rental_start_date`/`rental_return_date`; Planning
  schedules `planning.slot` shifts for employees/resources.
- Public CE `sale_renting`: `sale.order.is_rental_order`, `rental_start_date`,
  `rental_return_date`; `sale.order.line.is_rental`.
- Public Complete `website_sale_renting` stores the online rental window on the sale order
  and a `website.sale.renting` module can't know about Planning; `planning` defines
  `planning.slot` with `start_datetime`, `end_datetime`, `allocated_hours`, `name`.

**Design**
- `planning.slot.rental_order_id` (Many2one `sale.order`) links a shift to the online
  rental order it prepares; shown read-only on the shift form.
- `sale.order.planning_rental_slot_count` counts the linked shifts; a `Rental Shifts` stat
  button on the sale order form (visible only for rental orders) opens the Planning gantt/
  calendar/list filtered on the order.
- `sale.order.action_create_rental_shift` creates one unscheduled-resource Planning shift
  from the order window: `name` = 'Rental: <order>', start/end = rental dates, allocated
  hours = the rental duration in hours. A `Create Rental Shift` button on rental orders
  triggers it; non-rental orders are rejected with a `UserError`.
- No hooks; xpath on `sale.view_order_form` and `planning.complete_planning_slot_form`.

**Interpretation / limitations**
- The public Enterprise module name `website_sale_renting_planning` is not described in
  public docs; this bridge implements the most defensible, testable integration: a rental
  order -> Planning shift link with a smart button and one-click shift creation. It does
  NOT claim automatic resource assignment, availability calendars, or per-website rental
  planning rules (no public evidence for those specifics).
- The shift has no employee/resource pre-assigned; planners assign resources in Planning.
- Creating a shift does not auto-create further shifts when the rental dates change; the
  order button always exposes the current link.

**Verification**
- `tests/test_website_sale_renting_planning.py`: rental order flags, smart-button action
  domain, shift creation (dates, hours, link, count), non-rental rejection, inherited views.

## Shared notes

- Both modules are `auto_install` on their parent modules and `depends` only on Complete/CE
  modules. No `tr.po` translations are shipped in this pass (reported NOT DONE).
- Provenance records: `provenance/project_sale_subscription.yaml` and
  `provenance/website_sale_renting_planning.yaml` (track `original`, public sources only).
