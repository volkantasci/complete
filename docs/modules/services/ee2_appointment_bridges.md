# EE-2 P1-A — Appointment bridges (payment + website CRM)

Clean-room AGPL-3.0-only bridges extending the EE-1 appointment bridges (see [EE-1 appointment bridges](ee1_appointment_bridges.md)). Built from public Odoo 20 documentation and public CE source only; no Enterprise code or private spec was read.

## 1. `appointment_account_payment` — up-front payment at booking

**Public sources**
- Odoo 20 Appointment types guide, Options tab: "Enable *Up-front Payment* to require customers to pay at the time of booking." (https://www.odoo.com/documentation/20.0/applications/productivity/appointments/appointment_types.html)
- Public field references from the Odoo change explorer (public docs-derived): `appointment.type.has_payment_step` ("Up-front Payment"), `product_id` ("Booking Product"), `product_currency_id`; public forum/blog guidance that the option selects a service product whose price is the booking fee and that a link to Configure Payment Providers is shown.
- Public CE source: `account` (`account.move`, `account.payment`, portal invoice page `/my/invoices/<id>?access_token=...`), `account_payment` (`/invoice/transaction/<id>`, `payment.transaction._post_process`, `account.payment.register`), `payment` (`payment.provider`, `payment.transaction`), `product` (`service_tracking`, `sale_ok`).

**Design**
- `appointment.type`: `has_payment_step` (Boolean, "Up-front Payment"), `product_id` (M2O `product.product`, domain service + `sale_ok` + `service_tracking='no'`, default `product_booking_fees`), `product_currency_id` (related), constraint requiring a product when the option is on, `_get_booking_payment_amount` (per seat when `manage_capacity`, otherwise once per booking), `action_configure_payment_providers`.
- Data: `product_booking_fees` service product (price 50, no default taxes).
- `calendar.event`: `appointment_invoice_id`, computed `appointment_payment_status` (`none`/`pending`/`paid`) and `appointment_payment_pending`; on create, a pending booking of an up-front type gets a posted customer invoice and is forced to status `request`; confirming an unpaid booking raises a validation error; `action_appointment_pay` opens the invoice portal URL; `_appointment_confirm_on_payment` confirms a paid booking (chatter note); cron `Appointments: confirm paid bookings` (every 5 minutes) plus `payment.transaction._post_process` hook.
- Controllers: `AppointmentAccountPaymentController.appointment_form_submit` (overrides the base route) redirects to the booking invoice portal page when the type requires payment and the booking is pending; the calendar cancel route redirects with `state=paid_locked` for paid bookings instead of cancelling.
- Views: Options tab fields + Configure Payment Providers link; backend appointment form status/invoice/Pay Now; confirmation page payment banner + paid-lock warning; registration page up-front note.

**Verification**
- `tests/test_appointment_account_payment.py`: option/product/default data and view hooks, constraint, invoice creation + blocked confirmation + Pay Now action, free type without invoice, payment via `account.payment.register` and confirmation + cron, capacity per-seat pricing, and an HTTP end-to-end booking -> invoice redirect -> portal page -> payment transaction post-processing -> confirmed booking -> online cancellation blocked. Fresh DB `ee2_appt2_full1`: combined suite 44 tests, 0 failed, 0 errors; `/appointment_account_payment` 11 tests.

**Known limitations**
- Online payment requires a published provider; offline payments depend on the standard Register Payment flow + transaction post-processing/cron.
- Booking product must be a simple service; taxes/accounts follow CE defaults, no per-appointment overrides.
- Pending unpaid bookings hold slots (no automatic expiry); refunds do not automatically revert the booking status.
- Public docs only describe the checkbox and the Configure Payment Providers link; provider coverage is CE's (`payment_*` modules).

## 2. `website_appointment_crm` — website/UTM context to CRM opportunity

**Public sources**
- Public Odoo 20 documentation: "The Create Opportunity checkbox adds an opportunity to the CRM app for each scheduled appointment" and "The Website field selects which website this appointment type is published on, in a multi-website environment" (appointment_types.html); create-opps guide.
- Public CE source: `utm.mixin` / `utm.source`, `utm.medium`, `utm.campaign` tracking cookies (`odoo_utm_source`, ...), `website_crm` lead fields (UTM mixin on `crm.lead`, marketing group in the form); Complete `appointment_crm` (`create_opportunity`, opportunity builder) and `website_appointment` (`website_id`, `is_published`).

**Design**
- `appointment.type`: optional default `source_id`, `medium_id`, `campaign_id` (Options tab, shown when `create_opportunity` is set).
- `calendar.event`: `appointment_website_id`, `appointment_source_id`, `appointment_medium_id`, `appointment_campaign_id`. Bookings capture the current website and the request UTM parameters/cookies (via a route override on `appointment_form_submit` using `request.update_context`), falling back to the type's `website_id` and UTM defaults; a website booking defaults its medium to `utm_medium_website`.
- The bridge extends `appointment_crm`'s `_appointment_crm_build_opportunity` to copy those values onto the created `crm.lead`; `appointment_crm` remains the single creator (no duplicate opportunity).
- `crm.lead.appointment_website_id` shown on the Extra Info tab when set.
- `auto_install` when both `website_appointment` and `appointment_crm` are installed.

**Verification**
- `tests/test_website_appointment_crm.py`: auto-install boundary and views, type defaults propagated to event and opportunity, request UTM context override with exactly one opportunity, no opportunity when the option is disabled, and an HTTP website booking with UTM query parameters. Fresh DB `ee2_appt2_full1`: combined suite 44 tests, 0 failed, 0 errors; `/website_appointment_crm` 9 tests.

**Known limitations**
- Attribution is captured at booking time only; later UTM visits do not update an existing opportunity.
- No click-through or campaign analytics; only the UTM/website records are stored on event and lead.
- One opportunity per booking is preserved; the bridge never creates or reassigns opportunities itself.

## Provenance & process
- Track: `original` (new clean-room bridge modules), public documentation and public CE/Complete source only.
- Implementer session: `PENDING-SESSION` (this isolated subagent session; agent `ee2-appointment-bridges-2`; supervisor to fill from the DSH session log).
- Work order: `complete-coord/ee-parity-r1/work-orders/ee2-appointment-bridges.md`; WOA run `20270102-112824-ace012` (supervisor-managed).
- Turkish `tr.po` translations: NOT DONE in this pass (deferred to the i18n wave).
