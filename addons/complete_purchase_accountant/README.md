# complete_purchase_accountant

Purchase accrual entry point on Odoo 20 Community: opens Community's accrual wizard
from the selected purchase order lines, adds an accrual smart button to purchase
orders, Bills To Receive / Billed Not Received accrual lists on purchase order lines,
and the purchase accrual accounts in Settings. Original Complete feature (not an
Enterprise parity module); the accrual engine is Community's
`account.accrued.orders.wizard`.

## Features
- **Accrual wizard from purchase order lines** (`purchase.order.line.action_open_accrual_wizard`):
  supplies the method that Community's *Accrued Expense Entry* server action
  (`purchase.action_accrued_expense_entry_purchase_order_line`) calls. It returns an
  `ir.actions.act_window` for `account.accrued.orders.wizard` (target new, form view)
  with the selected lines as `active_ids`, today as the accrual entry date, and the
  accrual type chosen from the lines (`bills to receive`, or `billed not received`
  for prepaid expense candidates).
- **Purchase order accrual smart button** (`purchase.order.accrual_move_count`,
  `purchase.order.action_open_accrual_moves`): shows the active accrual entries linked
  to the order's lines and opens them in the accounting accrual list
  (`account_reports.AccrualListView`). Visible to account users when there is an
  accrual entry; no crash when there is none.
- **Bills To Receive / Billed Not Received lists**
  (`purchase.order.line` actions `action_purchase_order_line_accrual_bill_to_receive`
  and `action_purchase_order_line_accrual_billed_not_received`): list, search and
  pivot views using Complete's `account_reports.AccrualListView` list widget, filtered
  by the Community `bill_to_receive` / `prepaid_expense` search fields (which only
  accept the `in` operator), under **Invoicing > Review > Purchases**.
- **Purchase accrual settings**: `account_bills_to_receive_id` and
  `account_billed_not_received_id` on `res.config.settings` (related to the Community
  company fields, per company), shown in **Invoicing > Settings > Default Accounts**
  after **Product Accounts**.
- **At-date pivot aggregates**: `_read_group_select` /
  `_read_group_postprocess_aggregate` on `purchase.order.line` aggregate the non-stored
  `qty_received_at_date`, `qty_invoiced_at_date` and `amount_to_invoice_at_date` from
  the computed records in the current `accrual_entry_date` context (sum, avg, min,
  max).

## Dependencies
`purchase`, `account`, `account_reports` (Complete accounting reports provide the
accrual list view, widget and action).

## Tests

```
make test MODULES=complete_purchase_accountant
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`.

## Provenance
The provenance record is [provenance/complete_purchase_accountant.yaml](../../provenance/complete_purchase_accountant.yaml).
See [docs/module-authoring.md](../../docs/module-authoring.md).
