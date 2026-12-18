# POS Self-Order / Online Payment / Preparation Display

Auto-installed compatibility bridge that withholds online-paid self-orders from the Preparation Display until payment is confirmed.

- **Dependencies:** `pos_enterprise`, `pos_online_payment_self_order`
- **Auto-Install:** Yes
- **License:** AGPL-3

## Scope

- Self-orders paid through an online payment method only dispatch to preparation once their state reaches `paid` (or later).
- Pending checkout drafts on a POS config with `self_order_online_payment_method_id` are skipped by `_send_order` and `_should_send_to_preparation`.
- Successful payment status callbacks trigger order dispatch immediately.

## Tests

```
make test MODULES=pos_online_payment_self_order_preparation_display
```
