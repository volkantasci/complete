# Appointment Recruitment (`appointment_hr_recruitment`)

Clean-room AGPL-3.0-only bridge that schedules recruitment interviews with self-service booking links.

## Features
- Each `hr.applicant` gets a private `interview_invite_code` and a computed scheduling URL.
- `Send Interview Link` (applicant form header and Applications kanban menu) sends the `Recruitment: Schedule interview` email template with the private booking link.
- Public `/appointment/interview/<code>` route redirects to the recruiter's private `/book/<short_code>` page, only reachable through the emailed link.
- When the applicant books, the created `calendar.event` is linked to the applicant (`applicant_id`, `interview_invite_applicant_id`), added to the participants' calendars and shown by the `Meetings` smart button (No Meeting / 1 Meeting / Next Meeting / Last Meeting).
- `Schedule Interview` (applicant form header, kanban menu and Meetings smart button) opens the meeting calendar prefilled with the applicant and the private interview appointment type.

## Dependencies
`appointment`, `hr_recruitment` (auto-install when both are installed).

## Limitations
- The scheduling link is token-based (`appointment.invite.access_token`) rather than a dedicated one-time token table; the invite is kept private (`is_published=False`) and re-used for the applicant.
- The stage email-template auto-send relies on the standard Odoo `hr.recruitment.stage.template_id` mechanism; the template is shipped but not pre-assigned to First/Second Interview stages (matching the public docs).
- The `/appointment/interview/<code>` page redirects to the booked invitation; the applicant enters contact details on the standard appointment form.
- `calendar.event.applicant_id` is used for the applicant link; `applicant.meeting_ids` remains the source of truth for the smart button.

## Verification
Fresh-DB tests: `--test-tags /appointment_hr_recruitment` (see tests/test_appointment_hr_recruitment.py).
