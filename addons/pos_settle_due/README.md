# Point of Sale Settle Due (`pos_settle_due`)

Cashiers with Accounting Read-Only or Billing rights can see customer
receivable balances and credit-limit warnings in the Point of Sale customer
list, settle open customer invoices, credit notes and receipts from the
register, and record customer deposits against the customer receivable account.

Depends only on `point_of_sale`; installs itself automatically (`auto_install`)
when Point of Sale is installed. No menu and no settings screen are added.

## Scope

- `res.partner` gains non-stored receivable fields (`total_due`,
  `total_overdue`, `total_all_due`, `total_all_due_abs`, `total_all_overdue`,
  `invoices_amount_due`) visible to Accounting Read-Only and Billing groups. They
  are exposed to the POS data loader only for those users, converted to the POS
  register currency when it differs from the company currency.
- `res.partner.get_total_due` refreshes balances for the customer list and after
  settlements or deposits. `res.partner.deposit_money_from_pos` posts POS payment
  lines on the commercial partner's receivable account.
- `account.move.settle_invoices_from_pos` creates POS payment lines for the open
  session and reconciles them sequentially against the selected invoices' open
  receivable lines with `skip_invoice_sync=True`. It also resolves open transfer
  receivable lines left by a closed POS session (for example a Pay Later order
  closed into a session invoice and its transfer entry). Credit notes are netted
  against the selected invoices first.
- The `account.move.due.list` list view (`due_account_move_list_view`) supplies
  the **Invoices** multi-select modal with relative due dates, total and due sums
  and payment-state pills.
- POS frontend (`point_of_sale._assets_pos`): customer list balances and credit
  limit, amber **Credit limit reached!** banner, **Settle invoices** and
  **Deposit money** row actions, temporary settlement/deposit order on the
  Payment Screen (no Pay Later methods, forced invoice mode and locked customer
  during settlement, hidden change status and dynamic deposit amount during
  deposit), confirmation before discarding or posting a deposit, and balanced
  booking through the POS session.

## Rulings that affect behaviour

- Only users holding `account.group_account_readonly` or
  `account.group_account_invoice` receive the due fields, `account.move` POS
  metadata and config view ID; other cashiers get the standard payload with no
  receivable fields or invoice model.
- Pay Later is rejected for both settlement and deposit. Only cash and bank
  payment methods are accepted; amounts must be positive.
- Deposit posts to the commercial partner's receivable account, even when the
  selected contact is a child contact. A deposit larger than the open due leaves
  a negative receivable (shown as **Deposited** in the customer list).
- Settlement requires the exact total due without change; validating with Pay
  Later or non-zero change is blocked on the Payment Screen. A zero-amount deposit
  cannot be validated.
- The Invoices modal lists posted open/partial customer invoices, receipts and
  credit notes for the partner's commercial partner. Credit notes reduce the
  settlement total (synthetic line with a negative amount).

## Provenance

Clean-room implementation for slice 035-wave-d7-pos-displays from the slice
specification (`complete-specs/slices/035-wave-d7-pos-displays`).

## Tests

| Layer | Where |
|---|---|
| Manifest, view and install checks | `tests/test_install.py` |
| Receivable computation, POS data gating, currency conversion, settlement, POS
  transfer lines, deposits and access checks | `tests/test_pos_settle_due.py` |

Run on a fresh database clone with:

```
odoo -d <db> -i pos_settle_due --without-demo=all --stop-after-init
odoo -d <db> -u pos_settle_due --test-tags /pos_settle_due --without-demo=all --stop-after-init
```