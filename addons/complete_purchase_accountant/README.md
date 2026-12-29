# complete_purchase_accountant

Purchase accrual entry point on Odoo 20 Community: opens Community's accrual wizard
from the selected purchase order lines and adds an accrual smart button to purchase
orders. Original Complete feature (not an Enterprise parity module); the accrual
engine is Community's `account.accrued.orders.wizard`.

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

## Dependencies
`purchase`, `account`, `account_reports` (Complete accounting reports provide the
accrual list view and action the smart button opens).

## Scope of this chunk
Chunk 1 delivers the scaffold, the wizard entry point, the purchase order smart button,
tests, the Turkish terms and the provenance record. Deferred to later chunks: Bills To
Receive / Billed Not Received lists and menus built on `AccrualListView`, the purchase
accrual settings block, and `_read_group_select` at-date pivot support. See
[docs/modules/accounting/purchase_accountant.md](../../docs/modules/accounting/purchase_accountant.md).

## Tests

```
make test MODULES=complete_purchase_accountant,purchase,account,account_reports
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`.

## Provenance
The provenance record is [provenance/complete_purchase_accountant.yaml](../../provenance/complete_purchase_accountant.yaml).
See [docs/module-authoring.md](../../docs/module-authoring.md).
