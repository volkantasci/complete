# Purchase accountant (`complete_purchase_accountant`)

Original Complete feature (not an Enterprise parity module) for Odoo 20 Community.
It wires the Purchase app to Community's accrual engine and to the accrual list of
Complete's accounting reports: the wizard entry point, the purchase order smart
button, the **Bills To Receive** / **Billed Not Received** accrual lists and menus,
the purchase accrual accounts in Settings, and at-date pivot aggregates.

## Purpose
Community ships the accrual wizard (`account.accrued.orders.wizard`) and its
purchase-goodwill hooks, and the purchase list server action *Accrued Expense Entry*
(`purchase.action_accrued_expense_entry_purchase_order_line`) calls a method that no
Community module defines: `records.action_open_accrual_wizard()`. This module supplies
that entry point, surfaces the accrual lines and entries to the accountant, and lets
the accrual accounts be set from Settings.

## Chunk 1 scope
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

## Chunk 2 scope (this change)
- **Bills To Receive / Billed Not Received lists and menus**:
  - `view_purchase_order_line_list_accrual` (`purchase.order.line` list using
    `js_class="account_reports.AccrualListView"`, create/edit/delete off) with columns
    order, vendor, description, product, ordered quantity/unit, `qty_received_at_date`,
    `qty_invoiced_at_date` and `amount_to_invoice_at_date`.
  - `view_purchase_order_line_search_accrual`: order/vendor/product/description search,
    filters `bill_to_receive` and `prepaid_expense` (both `('field', 'in', [True])`, the
    only operator Community's `_search_prepaid_expense` / `_search_bill_to_receive`
    implement) and vendor/product/order/order-date group-by.
  - `view_purchase_order_line_pivot_accrual`: vendor/product rows with the three at-date
    measures.
  - Actions `action_purchase_order_line_accrual_bill_to_receive` (`[('bill_to_receive',
    'in', [True]), ('state', '=', 'purchase')]`) and
    `action_purchase_order_line_accrual_billed_not_received` (`[('prepaid_expense',
    'in', [True]), ('state', '=', 'purchase')]`), `view_mode=list,pivot`, the accrual
    list/search/pivot views, and `search_default_bill_to_receive` /
    `search_default_prepaid_expense` context.
  - Menus under Complete's existing **Invoicing > Review** (`account.account_audit_menu`)
    parent: **Purchases** (`menu_purchase_accrual`) with **Bills To Receive** and
    **Billed Not Received**, visible to `account.group_account_readonly` and
    `account.group_account_basic` (the same groups as the CE Review/Control menus).
    No accrual report engine is duplicated: the report/handler/list action remain in
    Complete's `account_reports`.
- **Purchase accrual settings block**: `res.config.settings` related fields
  `account_bills_to_receive_id` and `account_billed_not_received_id` (readonly=False,
  `check_company=True`, account domain excluding `off_balance`, `asset_receivable`,
  `liability_payable`) on the existing Community `res.company` fields, per company.
  `res_config_settings_view_form_purchase_accountant` inherits
  `account.res_config_settings_view_form` and inserts setting
  `complete_purchase_accrual_accounts` (**Purchase Accrual Accounts:**) immediately after
  the Community `product_accounts` setting inside **Default Accounts**, with the same
  `account.group_account_user` visibility as the surrounding block.
- **At-date pivot/aggregate support**: the Community fields `qty_received_at_date`,
  `qty_invoiced_at_date` and `amount_to_invoice_at_date` are non-stored computes
  depending on the `accrual_entry_date` context. `purchase.order.line._read_group_select`
  maps `:sum`/`:avg`/`:min`/`:max` on those fields to the `id:recordset` SQL aggregate, and
  `_read_group_postprocess_aggregate` aggregates the records' computed values under the
  caller's context. Stored aggregates keep their normal SQL path; group domains and
  counts are unchanged.
- **Tests**: fresh-DB `TransactionCase` tests for views, action domains, menus and
  visibility, list domains on real bill-to-receive/prepaid lines, actions as an accountant
  user, settings fields/persistence/arch anchor, at-date `_read_group` and
  `formatted_read_grouping_sets` totals against the computed record values, the
  `accrual_entry_date` context, and the Turkish terms; a `HttpCase` Chrome smoke opens the
  Bills To Receive list (vendor row, three measures) and switches to the pivot view.

## Limitations
- The list/search/pivot actions use the default accrual date context: Community's
  at-date computes fall back to today's `qty_received`/`qty_invoiced` unless
  `accrual_entry_date` is in the context, so the menus show today's position. The
  `AccrualListView` banner (`account.report.get_accrual_list_info`) uses the
  `accrual_date`/`date` context or today; these actions pass neither, so a past-date
  header is not added.
- The at-date aggregates pull the records of each group and compute in Python, so they
  are exact for the current records but cost one record read per group; `:recordset`
  and other custom aggregate functions are not supported for the at-date fields.
- `qty_received_at_date` reflects the manual received quantity on service lines (no
  stock receipt history at date); with `purchase_stock` installed the Community stock
  overrides apply through the same compute.

## Accrual engine relied on (Community public APIs)
The wizard is Community's: `_get_accrual_lines`, `_compute_move_vals`,
`create_entries`, `_get_accrual_main_line_vals` and the purchase overrides. Entries are
created in `purchase.order.line.accrual_move_ids` by the wizard itself; active entries
are detected with `account.move._get_active_accrual_domain`. The at-date fields and
their context dependency are Community's; this module only adds their aggregate SQL
mapping. It does not override or copy the accrual engine and does not duplicate the
audit list.

## Provenance and tests
- Provenance: [provenance/complete_purchase_accountant.yaml](../../../provenance/complete_purchase_accountant.yaml)
- README: [addons/complete_purchase_accountant/README.md](../../../addons/complete_purchase_accountant/README.md)
- Verification: `make test MODULES=complete_purchase_accountant` — fresh DB,
  `0 failed, 0 error(s) of 15 tests` (module: 21 tests, including the Chrome smoke);
  `make gate` and `ruff check .` clean (2026-12-29).
