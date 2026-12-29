# Purchase accountant (`complete_purchase_accountant`)

Original Complete feature (not an Enterprise parity module) for Odoo 20 Community.
It wires the Purchase app to Community's accrual engine and to the accrual list of
Complete's accounting reports.

## Purpose
Community ships the accrual wizard (`account.accrued.orders.wizard`) and its
purchase-goodwill hooks, and the purchase list server action *Accrued Expense Entry*
(`purchase.action_accrued_expense_entry_purchase_order_line`) calls a method that no
Community module defines: `records.action_open_accrual_wizard()`. This module supplies
that entry point and surfaces the resulting accrual entries on the purchase order,
so an accountant can accrue received-not-billed purchases from the order lines and
see the active accrual entries of an order.

## Chunk 1 scope (this change)
- **`purchase.order.line.action_open_accrual_wizard()`**: returns an
  `ir.actions.act_window` for `account.accrued.orders.wizard` (target `new`, form view),
  with `active_model='purchase.order.line'`, `active_ids=self.ids`,
  `default_accrual_type` (bills to receive, or billed not received when the selected
  lines' amount to invoice is negative), `default_date`/`accrual_entry_date` today,
  and `accrual_allow_mixed_currencies=True`. Works through the Community server action.
- **`purchase.order.accrual_move_count` / `action_open_accrual_moves()`**: counts the
  accrual entries linked to the order's lines that are active today (posted, not yet
  reversed or cancelled as of today, using `account.move._get_active_accrual_domain`),
  and opens them in `account_reports.action_view_account_accrual_entries` (the
  `account_reports.AccrualListView` list) filtered to those entries.
- **`purchase.purchase_order_form`**: an `oe_stat_button` in `//div[@name='button_box']`
  showing the count, hidden at zero, for `account.group_account_user` and
  `account.group_account_invoice`.
- **Tests**: fresh-database `TransactionCase` tests for the wizard entry point (direct
  and through the CE server action), the receive-without-bill accrual and reversal,
  duplicate exclusion, and the order smart button (count, action, view).

## Accrual engine relied on (CE public APIs)
The wizard is Community's: `_get_accrual_lines`, `_compute_move_vals`,
`create_entries`, `_get_accrual_main_line_vals` and the purchase/sale overrides.
Entries are created in `purchase.order.line.accrual_move_ids` by the wizard itself;
active entries are detected with `account.move._get_active_accrual_domain`.
The module does not override or copy that engine and does not duplicate the audit list.

## Next chunks (not in chunk 1)
- Bills To Receive / Billed Not Received list actions and menus on `purchase.order.line`
  using `account_reports.AccrualListView`.
- Purchase accrual settings block (`account_bills_to_receive_id` /
  `account_billed_not_received_id`) anchored to the product accounts setting.
- `_read_group_select` at-date pivot support on `purchase.order.line`.

## Provenance and tests
- Provenance: [provenance/complete_purchase_accountant.yaml](../../../provenance/complete_purchase_accountant.yaml)
- README: [addons/complete_purchase_accountant/README.md](../../../addons/complete_purchase_accountant/README.md)

