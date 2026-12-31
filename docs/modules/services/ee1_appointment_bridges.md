# EE-1 P1-A — Appointment bridges

Clean-room AGPL-3.0-only bridges that bring the three Enterprise appointment integrations to Complete. Each module is `auto_install`, depends only on Complete/CE modules, and is built from public Odoo 20 documentation and public CE/Complete source — no Enterprise code or private spec was read.

## 1. `website_appointment` — publish appointment types on websites

**Public sources**
- Odoo 20 Appointment types guide, "Options tab" and "Publishing an appointment": the `Website` field selects which website an appointment type is published on in a multi-website environment; published types show a `Published` ribbon and are visible to website visitors, unpublished ones are not (https://www.odoo.com/documentation/20.0/applications/productivity/appointments/appointment_types.html).
- Public CE `website` multi-website mixin (`website.multi.mixin`, `website.group_multi_website`) and `website.menu`.

**Design**
- `appointment.type` inherits `website.multi.mixin` (`website_id`) and keeps the existing `is_published` flag owned by Complete `appointment`.
- `_website_appointment_types_for_site(site)` returns active, published types with no `website_id` or the given website.
- `WebsiteAppointmentController` extends `AppointmentController` (route inheritance, no duplicate route): `/appointment` directory filters by the current website; `/appointment/<slug>` rejects types assigned to another website with 403; invite-token bookings (`/book/<short_code>`, `/appointment/interview/<code>`) stay usable on any website.
- A `Published` ribbon is added on the appointment type form and kanban when `is_published` is set; the `Website` field is shown in the Options tab for multi-website users; `Go to Website` opens `/appointment/<id>`.
- Each website with at least one published type gets an `Appointments` (`/appointment`) menu entry under the site main menu; the entry is removed when no published type remains.

**Verification**
- `tests/test_website_appointment.py`: website visibility helper across two websites, `Published` ribbon and `Website` field in form/kanban views, menu creation/removal, HTTP directory filtering with the forced website session, 403 for a type published on another website, 200 for shared types.
- Base Complete `appointment` suite (`/appointment`) re-run together with `/website_appointment` on a fresh DB: 18 tests, 0 failed.

**Known limitations**
- Uses the standard `website.multi.mixin` + `is_published` fields; no separate per-website published flag (matches the documented single `Website` selector).
- Website menu label is not localised by the module itself; it follows the activated languages.

## 2. `appointment_crm` — create opportunities from appointments

**Public sources**
- "Create opportunities from appointments" (https://www.odoo.com/documentation/20.0/applications/productivity/appointments/create-opps.html): Options tab `Create Opportunities` checkbox; opportunity created for each scheduled appointment; answers to booking questions in Internal Notes; contact information copied; appointment listed in the opportunity chatter; salesperson = type creator for resource-based types, booked user for user-based types.
- Public CE `crm.lead` (`contact_name`, `partner_name`, `email_from`, `phone`, `description`, `user_id`, `type='opportunity'`) and `crm` chatter/meeting support.

**Design**
- `appointment.type.create_opportunity` boolean (`Create Opportunity`) added to the Options tab.
- `calendar.event.appointment_opportunity_id` (M2O `crm.lead`, `ondelete=set null`) links each booking to its opportunity.
- On `calendar.event.create`, bookings of an enabled type that are not cancelled build a `crm.lead` (`type='opportunity'`): name `Appointment: <type>`, contact name/email/phone from the booker, partner when the booker is an individual contact, `description` HTML built from `appointment.answer.input` answers (Internal Notes), and `user_id` = booked user for user-based types or the appointment type creator (`create_uid`) for resource-based types.
- Creating answers later refreshes the opportunity Internal Notes; the appointment is logged in the opportunity chatter (`mail.mt_note`) with name, start time, location and booker.
- `crm.lead` gets an `Appointment Bookings` smart button and `appointment_count` computed from `appointment_event_ids`.

**Verification**
- `tests/test_appointment_crm.py` (fresh DB, `/appointment_crm`): option flag and view presence, opportunity creation with salesperson/contact/notes/chatter, answer-driven Internal Notes, resource-based type creator salesperson, and no opportunity when the option is off or the booking is cancelled.

**Known limitations**
- Opportunities are created once per booking; cancelling the booking does not delete or close the opportunity.
- No automatic conversion to a customer or invoice beyond standard CRM actions.

## 3. `appointment_hr_recruitment` — self-service interview scheduling

**Public sources**
- "Schedule interviews" (https://www.odoo.com/documentation/20.0/applications/hr/recruitment/schedule_interviews.html): applicant `Meetings` smart button states (No Meeting / 1 Meeting / Next Meeting / Last Meeting), `Schedule Interview` action from the applicant form and Applications kanban, `Recruitment: Schedule interview` email template on interview stages, private scheduling link only accessible through the emailed link, meeting linked to the applicant and added to participants' calendars.
- Public CE `hr_recruitment` (`hr.applicant.action_create_meeting`, `meeting_ids`, `meeting_display_*`, stage `template_id`) and Complete `appointment` (`appointment.invite`, `/book/<short_code>`, `/appointment/...`).

**Design**
- `hr.applicant` gains `interview_invite_code` (private URL-safe token), `interview_type_id`, `interview_invite_id` and computed `interview_invite_url` (`/appointment/interview/<code>`).
- `action_schedule_interview()` creates/uses a private `appointment.type` (category `anytime`, `is_published=False`, staff = recruiter user) and an `appointment.invite` carrying the applicant token, then sends the `Recruitment: Schedule interview` mail template to the applicant via `message_post_with_source`.
- `/appointment/interview/<code>` redirects to the invite's `/book/<short_code>` page; the private invite token authorises the booking (`_validate_invite_and_access` on `AppointmentController` already accepts invite tokens).
- `calendar.event` gains `interview_invite_applicant_id`; on create, when the event comes from an applicant invite (or the field is set), it links `applicant_id`, adds the applicant and organiser partners, and posts a note on the applicant. The appointment type's `appointment_type` is prefilled by `action_create_meeting`.
- The applicant form header and Applications kanban menu get `Schedule Interview` / `Send Interview Link`; the form shows the scheduling URL and interview type. The Meetings smart button uses CE's existing `meeting_display_text/date` over `meeting_ids`.
- `search_create_anytime` accepts `applicant_code` and returns the applicant's private invite URL (JSON-RPC), keeping multi-website base URLs from the invite record.

**Verification**
- `tests/test_appointment_hr_recruitment.py` (fresh DB, `/appointment_hr_recruitment`): invite code/URL, scheduling action creating the private type/invite/email, missing-email error, `action_create_meeting` context and event-applicant linking, Meetings smart-button states (No Meeting / 1 Meeting / Next Meeting / Last Meeting), view hooks, and an HTTP end-to-end self-service booking flow (link redirect, private page, JSON-RPC slots, submit -> event linked to applicant and participants).

**Known limitations**
- The private interview type is an `anytime` appointment type owned by the recruiter; `appointment.type` has no per-applicant token table, so the applicant token rides on `appointment.invite.access_token`.
- The `Recruitment: Schedule interview` template is shipped but not pre-assigned to `First Interview`/`Second Interview` stages (mirrors the documented opt-in configuration).
- No SMS notification (IAP SMS is out of scope by policy).
- The form shows a computed URL but the invite is created on first scheduling action; creating an applicant alone only stores the token.

## Provenance & process
- Track: `original` (new bridge modules), clean-room from public documentation and public CE/Complete source only.
- Implementer session: `d2f9ebd8-a255-4584-ab6e-8d4008c8d511`.
- Work order: `complete-coord/ee-parity-r1/work-orders/ee1-appointment-bridges.md`; WOA run `20261231-163357-65b387` (supervisor-managed).
- Turkish `tr.po` translations: NOT DONE in this pass (time-boxed); see per-module provenance `approvals`.
