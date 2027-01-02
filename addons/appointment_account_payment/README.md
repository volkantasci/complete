# Appointment Account Payment (`appointment_account_payment`)

Clean-room AGPL-3.0-only bridge that brings the documented **Up-front Payment** option to Queen/Complete appointments using standard Community accounting and payment modules.

## Features
- `Up-front Payment` (`has_payment_step`) checkbox on the appointment type Options tab, with a `Booking Product` service product selector and a `Configure Payment Providers` link.
- A default `Booking Fees` service product (price 50, no default taxes) is created on install and preselected for new appointment types.
- Bookings of an up-front payment type stay `Request` until paid:
  - A posted customer invoice (`account.move`) is created for the booking fee on the booker contact; the service is charged per seat when `Manage Capacities` is on, otherwise once per booking.
  - Confirming a booking (`Confirm`, `action_set_appointment_booked`) before the invoice is paid raises a validation error.
  - The public confirmation page shows a `Payment pending` banner with a `Pay Now` button that opens the invoice portal page (`/my/invoices/<id>?access_token=...`).
  - The public booking submit redirects the customer straight to that invoice portal page when the type requires payment; the appointment itself is already created (pending).
  - When the invoice is paid (portal payment transaction post-processing, or the 5-minute cron `Appointments: confirm paid bookings`), the booking is confirmed (`Booked`) and a chatter note is posted.
  - Paid bookings cannot be cancelled online (`state=paid_locked` warning on the confirmation page); the appointment remains active.
- Backend appointment form shows the `Booking Payment` status, the booking invoice and a `Pay Now` button.

## Dependencies
`appointment`, `account_payment` (which pulls `account` and `payment`). `auto_install` when both are installed.

## Verification
Fresh-DB tests: `--test-tags /appointment_account_payment` (see `tests/test_appointment_account_payment.py`): option/product/default data and form hooks, missing-product validation, invoice creation and booking blocking, free type without invoice, paid-booking confirmation via payment register and cron, capacity per-seat pricing, and an HTTP end-to-end booking -> invoice redirect -> portal payment -> confirmation/cancel lock flow.

## Limitations
- Online payment requires a configured, published payment provider (e.g. Stripe, PayPal, Demo); offline payments use the standard invoice registration (`Register Payment`) which does not auto-confirm until the invoice is posted as paid and the cron/transaction hook runs.
- Booking product must be a service with `sale_ok` and `service_tracking = 'no'`; other service-tracking products (events, project tasks, etc.) are excluded by the field domain.
- The invoice uses the product's standard taxes and the company's standard accounts; no per-appointment tax or discount override is provided.
- Price is read from the product's sales price at booking time; changing the product price later does not re-bill existing invoices. Multi-currency relies on the product currency.
- The booking is created as a pending appointment and holds its slot while payment is pending; abandoned unpaid bookings must be cancelled manually (no automatic expiry).
- Refunds are standard account refunds; paid bookings stay confirmed after a refund (manual status action required).
- Cancelling a paid booking online is blocked; staff can still cancel from the backend (a backend cancellation does not automatically issue a refund).
