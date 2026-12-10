# Türkiye - Nilvera E-Invoice Subscriptions (`l10n_tr_nilvera_einvoice_subscription_sale`)

Clean-room Odoo 20.0 AGPL-3 auto-install bridge connecting `sale_subscription` with `l10n_tr_nilvera_einvoice`.

## Features

- Adds indexed `deferred_start_date` and `deferred_end_date` fields to `account.move.line` and populates them from subscription billing cycles in `sale.order.line._prepare_invoice_line()`.
- Exports `cac:InvoicePeriod` (`cbc:StartDate` / `cbc:EndDate`) inside UBL-TR 1.2 invoice headers from the lowest-sequence recurring product line having both dates populated.
- Surfaces a danger-level `tr_invalid_subscription_dates` alert with a **View Invoice(s)** action in the Send & Print dialog whenever dated product lines on a Turkish invoice disagree on start or end date.

## Screenshots

![Send & Print subscription date mismatch alert](../../docs/assets/l10n_tr_nilvera_einvoice_subscription_sale/06-send-print-subscription-date-alert.png)

## License

`AGPL-3.0-only`
