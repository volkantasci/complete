# Website Appointments (`website_appointment`)

Clean-room AGPL-3.0-only bridge that publishes appointment types on websites.

## Features
- `Website` field on `appointment.type` (visible with multi-website) selecting the website a type is published on.
- Published ribbon on the appointment type form and kanban when `is_published` is set.
- Website directory (`/appointment`) and booking page filter types by the current website (unassigned types stay visible everywhere; types assigned to another website are hidden/403).
- An `Appointments` website menu entry is created per website with published types and removed when none remain.
- `Go to Website` smart button on the appointment type form.

## Dependencies
`appointment`, `website` (auto-install when both are installed).

## Limitations
- Website menu entry is created/deleted automatically; renaming it in the website editor is kept until the last published type is removed.
- Website-specific booking is resolved from the website served for the request; no per-website theme/asset override is provided.

## Verification
Fresh-DB tests: `--test-tags /website_appointment` (see tests/test_website_appointment.py).
