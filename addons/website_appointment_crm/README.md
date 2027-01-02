# Website Appointment CRM (`website_appointment_crm`)

Clean-room AGPL-3.0-only bridge between `website_appointment` and `appointment_crm`: it carries the website and UTM context of a website booking into the CRM opportunity created for that booking.

## Features
- `auto_install` when both `website_appointment` and `appointment_crm` are installed.
- Default acquisition fields on `appointment.type` (Options tab, shown when `Create Opportunity` is enabled): `Source`, `Medium`, `Campaign`.
- `calendar.event` records the booking's website and UTM values (`appointment_website_id`, `appointment_source_id`, `appointment_medium_id`, `appointment_campaign_id`), taken from the HTTP request (current website + `utm_source`/`utm_medium`/`utm_campaign` parameters or the standard UTM cookies) and falling back to the type defaults; a booking made on a website defaults to the `Website` medium.
- The opportunity created by `appointment_crm` receives the same website and UTM values in one pass (no second opportunity is created; `appointment_crm` remains the only creator).
- `crm.lead` gets an `Appointment Website` field shown on the Extra Info tab when set.

## Dependencies
`website_appointment`, `appointment_crm` (auto-install when both are installed).

## Verification
Fresh-DB tests: `--test-tags /website_appointment_crm` (see `tests/test_website_appointment_crm.py`): auto-install, form/lead view hooks, type defaults propagation to event and opportunity, request UTM context override with a single opportunity, and an HTTP booking flow with UTM parameters.

## Limitations
- One opportunity per booking, created by `appointment_crm`; the bridge only adds the website/UTM values to that opportunity and never re-opens or re-assigns it.
- UTM values come from the request parameters/cookies at booking submit time; a later visit with different UTM parameters does not update an existing opportunity.
- No click-through/attribution analytics beyond storing the website and UTM records on the event and lead.
