# Batch Payments (Complete Clean-Room Edition)

Groups confirmed customer and vendor payments (`inbound` / `outbound`) from a shared bank journal
and payment method into sequenced batch deposits (`BATCH/IN/` and `BATCH/OUT/`) for unified bank
statement reconciliation, file export tracking, validation/warning dialogs, double-batch guards,
printable QWeb PDF batch summaries, and Odoo 20 `is_matched` settlement tracking.

- **Batch typing and candidates:** the batch type follows the first payment's method type, mixed
  inbound/outbound payments under one method/journal are accepted, and candidate selection no
  longer filters by payment direction.
- **Suggestions and ordering:** sent-batch suggestions match currency and residual amount within
  currency rounding, with a preferred-ids ordering hook for the selection dialog.
- **List, report and unreconciliation:** the list hides Amount by default and shows Residual
  Amount; the report formats the date and unsigned total; unreconciling a batch payment resets and
  reposts payments without touching linked invoices or the batch itself; the error wizard uses the
  payment model's current valid states.

License: AGPL-3.0-only.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/sepa_payments/`:

![Batch Payments List](../../docs/assets/sepa_payments/03-batch-payments-list.png)

![Batch Payment Sent](../../docs/assets/sepa_payments/04-batch-payment-sent.png)

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/account_batch_payment/`:

![Customer Batch Payments List](../../docs/assets/account_batch_payment/01-batch-payments-list.png)

![Customer Batch Payments List (Dark)](../../docs/assets/account_batch_payment/02-batch-payments-list-dark.png)

![Customer Batch Payments List (Mobile)](../../docs/assets/account_batch_payment/03-batch-payments-list.mobile.png)

![Batch Payment Form](../../docs/assets/account_batch_payment/04-batch-payment-sent.png)
