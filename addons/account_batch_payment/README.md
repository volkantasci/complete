# Batch Payments (Complete Clean-Room Edition)

Groups confirmed customer and vendor payments (`inbound` / `outbound`) from a shared bank journal
and payment method into sequenced batch deposits (`BATCH/IN/` and `BATCH/OUT/`) for unified bank
statement reconciliation, file export tracking, validation/warning dialogs, double-batch guards,
printable QWeb PDF batch summaries, and Odoo 20 `is_matched` settlement tracking.

License: AGPL-3.0-only.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/sepa_payments/`:

![Batch Payments List](../../docs/assets/sepa_payments/03-batch-payments-list.png)

![Batch Payment Sent](../../docs/assets/sepa_payments/04-batch-payment-sent.png)
