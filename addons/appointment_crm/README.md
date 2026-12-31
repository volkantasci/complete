# Appointment CRM (`appointment_crm`)

Clean-room AGPL-3.0-only bridge that creates CRM opportunities from scheduled appointments.

## Features
- `Create Opportunity` option on `appointment.type` (Options tab).
- Each non-cancelled booking of an enabled type creates a `crm.lead` of type Opportunity.
- Salesperson: booked user for user-based types, appointment type creator for resource-based types.
- Contact name/e-mail/phone copied from the booker; booking question answers written to Internal Notes.
- The appointment is logged in the opportunity chatter and reachable through a bookings smart button.

## Dependencies
`appointment`, `crm` (auto-install when both are installed).

## Limitations
- Opportunities are created once per booking; later edits to answers do not rewrite existing notes.
- Cancelling a booking does not delete the already-created opportunity.

## Verification
Fresh-DB tests: `--test-tags /appointment_crm` (see test_appointment_crm.py).
