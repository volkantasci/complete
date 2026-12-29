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

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/sale_subscription/`:

![Subscriptions List](../../docs/assets/sale_subscription/01-subscriptions-list.png)

![Subscriptions Kanban](../../docs/assets/sale_subscription/02-subscriptions-kanban.png)

![Subscription Form (Dark)](../../docs/assets/sale_subscription/03-subscription-form-dark.png)

![Subscription Form (Mobile)](../../docs/assets/sale_subscription/03-subscription-form.mobile.png)

![Subscription Form](../../docs/assets/sale_subscription/03-subscription-form.png)

![MRR Reporting](../../docs/assets/sale_subscription/04-mrr-reporting.png)
