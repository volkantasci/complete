# Subscriptions (`sale_subscription`)

Standalone AGPL-3.0-only recurring subscriptions application for Odoo 20 Community:
7-state contract lifecycle on `sale.order`, recurring plans, prorated upsells and
renewals, pause/resume and close reason workflows, automated billing and expiration
crons, MRR/ARR logs, MRR Breakdown / Timeline / Retention Cohort reporting, and
`/my/subscriptions` customer portal self-service.

## Refunds, payments, upsell pricing and renewal close reasons (048 R29–R34)

- **R29 — Upsell refunds and the refund/unpost next-invoice reset.** Posting a
  subscription invoice advances `Next Invoice` to the day after its deferred
  period end; posting a full out-refund that matches the reversed move (same
  subscription, currency and total) resets `Next Invoice` back to the earliest
  deferred period start and logs the reset in the chatter. Partial or mismatched
  refunds leave the date alone and post a message asking to check it. Refunds of
  upsell orders follow the normal invoice path and do not touch the parent
  contract's next invoice date. Resetting a posted subscription invoice (or a
  resettable refund) back to draft reverses the posting effect under the same
  condition; non-resettable refunds are skipped. Deferred period dates are only
  written to invoice lines of recurring subscription lines; non-recurring lines
  carry none.
- **R30 — Draft invoices cancelled for every paid subscription transaction.** A
  `payment.transaction` whose linked orders are subscription orders cancels their
  draft invoices in the transaction's invoicing path (`_invoice_sale_orders`)
  before creating and posting the new invoice, including partial payments and
  multi-order transactions.
- **R31 — Rounded prorated upsell discount and recompute on plan/start changes.**
  The upsell line discount combines the period ratio and the parent line's
  discount and is rounded to the currency-neutral **Discount** Decimal Precision.
  Changing the plan or start date of a draft/sent upsell order recomputes the
  discount of its recurring lines; confirmed orders are not recomputed.
- **R32 — Stable parent-line linkage.** Each upsell line keeps its own parent line
  when that parent is still a matching candidate (same product, unit, rounded
  price, plan, currency and name), so editing one of several equivalent lines no
  longer re-links it to another line.
- **R33 — End-date tracking notification only while running.** End-date changes
  on running subscriptions (In Progress/Paused) use the comment subtype and email
  followers; writes on draft/quotation and churned/renewed subscriptions post an
  internal note only.
- **R34 — Renewal close reason.** Confirming a renewal order (or closing the
  parent on renewal) sets the parent's close reason to the protected **Renewed**
  reason whatever its previous state, replacing the baseline churned/end-of-contract
  distinction.

## Billing dates, plan rules, reporting, portal and demo (048 R35–R44)

- **R35 — Future next-invoice date.** `_get_future_next_invoice_date` adds one billing
  period, minus one day, and for plans aligned to the period start snaps month plans
  to the first of the month and year plans to 1 January (so the result is the last day
  of the current month or 31 December). The result never passes the subscription end
  date, and the stored next invoice date is untouched.
- **R36 — Recurring invoice cron.** Invoiceable recurring lines are fetched once and
  grouped by order with `grouped()`; a subscription without invoiceable lines follows
  the free-contract date update path rather than a dictionary default. After automatic
  payment handling, the contract-in-exception flag is cleared when a batch
  subscription has a pending transaction or when the automatic payment produced at
  least one invoice and none is still draft. Subscriptions with a saved payment token
  create an online token transaction for their recurring invoice; no partner-country
  guard or unlink is applied.
- **R37 — Refused-then-raised payment flow.** While the recurring invoice cron runs,
  the invoice-cron context flag makes `payment.transaction` skip its own post-processing
  (`_try_post_process` and `_post_process`), so a refused transaction leaves the
  pending-transaction flag set. The payment handler catches the error, rolls back the
  cron progress cursor, keeps the draft invoice (unlinking only when no transaction was
  created), and sends a payment-failure mail to the responsible user with the
  reference-based subject. The R36.2 pending-transaction condition then clears the
  exception flag; on the next run a stale draft invoice is cancelled before a fresh
  one is created.
- **R38 — Plan pricing-rule domain.** The `subscription_rule_ids` list keeps plan rules
  whose product template is active or unset; server-side it uses a custom SQL `EXISTS`
  subquery on `product_template` (no ORM join onto the related active field), and the
  client fields description returns the plain equivalent domain.
- **R39 — Subscription report conversion rate.** Recurring amounts are multiplied by
  `consolidation_rate / order currency rate` outside the aggregates, and the report
  groups by `consolidation_rate` whenever that expression is not the constant 1.
- **R40 — Portal payment form document token.** Rendering the subscription payment
  form checks the subscription order/invoice with `_document_check_access` and its own
  document access token; the payment-token fallback (partner/amount/currency token plus
  sudo load) is removed for subscription orders and invoices. Extra subscription form
  values (renewed state, `is_subscription`, invoice access token) remain unchanged.
- **R41 — Kanban state read-only.** The kanban `subscription_state` grouping field is
  declared `readonly="1"`; no editable state badge is rendered on the cards.
- **R42 — Recurring flag guard.** Toggling `recurring_invoice` on an unsaved product
  template does not query confirmed order lines; the onchange on a saved template with
  confirmed lines reverts the flag and returns a warning.
- **R43 — Unpost reset.** Covered by the merged `account.move.button_draft` /
  `_undo_subscription_post_effect` implementation (R29.2): unposting a posted
  subscription invoice resets the next invoice date to the period start, idempotently
  across post/unpost cycles.
- **R44 — Demo data.** Demo subscriptions are confirmed through the shared
  `sale.order._action_confirm_demo` helper (resetting and re-confirming on reinstall)
  and the recurring demo pricing items are plan-bound pricelist items with an empty
  pricelist.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/sale_subscription/`:

![Subscriptions List](../../docs/assets/sale_subscription/01-subscriptions-list.png)

![Subscriptions Kanban](../../docs/assets/sale_subscription/02-subscriptions-kanban.png)

![Subscription Form (Dark)](../../docs/assets/sale_subscription/03-subscription-form-dark.png)

![Subscription Form (Mobile)](../../docs/assets/sale_subscription/03-subscription-form.mobile.png)

![Subscription Form](../../docs/assets/sale_subscription/03-subscription-form.png)

![MRR Reporting](../../docs/assets/sale_subscription/04-mrr-reporting.png)
