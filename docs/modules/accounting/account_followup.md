# Customer follow-up (Cari Hesap Takibi)

Original Complete module `complete_account_followup`: partner follow-up totals, a
manual/batch **Send Reminder** surface on customer invoices and a Turkish
**Cari Hesap Mutabakat Formu** PDF, built thin on the existing OCA
`account_credit_control` engine and Complete `account_reports`. It is not an
Enterprise parity slice; no Enterprise code or text was used.

## Purpose

The daily accounting workflow needs three things that the existing engines do not
put in one place:

1. partner-level figures (total due, total overdue, overdue invoice count, last
   reminder, follow-up status) with no-follow partners excluded;
2. a **Send Reminder** action on a customer invoice and a batch wizard for several
   invoices/partners that sends an email or prints a reminder letter without
   duplicating a reminder on a second click;
3. a Turkish balance confirmation form (TTK m. 94, 30-day wording) for TR companies.

The heavier dunning engine (policies, levels, runs, communications, letters) stays in
OCA `account_credit_control`; the module reuses its policies, levels, runs, lines and
email templates instead of implementing another one.

## What already exists vs what this module adds

Verified on a fresh database and from CE/OCA/Complete source:

- OCA `account_credit_control` provides `credit.control.policy` (with
  `credit.control.policy.level`, channels email/letter/phone, delay modes
  `net_days`/`end_of_month`/`previous_date`), `credit.control.run`
  (`generate_credit_lines`, `set_to_ready_lines`, `run_channel_action`),
  `credit.control.line` (states draft/ignored/queued/to_be_sent/sent/error/
  email_error; duplicate prevention per move line and level), and
  `credit.control.communication` (email sending and letter printing).
  Menus: Credit Control runs/policies/lines and manual follow-ups; partner
  **Credit Control** page and Credit Control stats button.
- OCA `partner_statement` provides Partner Statement, Outstanding/Activity
  statements and XLSX exports.
- Complete `account_reports` provides **Customer Statement** and **Open Items**
  (`report_handlers_ledgers.py`), the `account.report.send` wizard, and
  partner ledger / aged receivable handlers.
- **Missing before this module:** partner follow-up totals/status on the partner
  form and a follow-up list; an invoice-level **Send Reminder** button and a batch
  reminder wizard with duplicate prevention and an overdue preview; a Turkish
  balance confirmation form; and an optional daily cron that runs the OCA policy
  and sends ready reminders.

## Deliverables

| Surface | XML id / field | Behaviour |
|---|---|---|
| Partner totals | `followup_total_due`, `followup_total_overdue`, `followup_overdue_invoice_count`, `followup_last_reminder_date`, `followup_status` | Computed from posted unreconciled receivable journal items and sent `credit.control.line` records; partners with the `No follow` policy show 0/No Follow-up. |
| Invoice action | `account.move.action_followup_send_reminder` | Posted customer invoices only; opens the wizard prefilled with the invoice and partner. |
| Batch wizard | `complete.followup.reminder.wizard` | Previews overdue invoices (HTML + count + amount), sends email reminders or letter PDFs, attaches the mutabakat PDF on TR companies when requested, registers a sent credit control line once per invoice. |
| Mutabakat PDF | `complete_account_followup.mutabakat_report` | `res.partner` QWeb PDF/HTML with the open receivable list, confirmed balance and TTK m. 94 30-day wording; attached to reminders when the company country is TR, refused otherwise. |
| Invoice reminder PDF | `complete_account_followup.invoice_reminder_report` | Payment reminder letter for an invoice, used by the letter channel. |
| Cron | `ir.cron` "Customer Follow-up: run credit control policies and send reminders" (inactive by default) + `res.company.followup_auto_reminder` | One OCA `credit.control.run` per company per day, `generate_credit_lines`, `set_to_ready_lines`, `run_channel_action`; a second call on the same day reuses the run and creates no duplicate lines. |
| Views | Partner **Follow-up** page, **Customer Follow-up** list/action, invoice **Send Reminder** button, Settings > Invoicing > Automatic payment reminders | Menus under Invoicing > Customer Follow-up. |

## Design decisions

- **Thin on OCA, no second engine:** the wizard only creates a `credit.control.line`
  at the first policy level (`sent`) when an invoice has no active line for that
  policy; the OCA duplicate rule (move line × level) and its run/communication
  flow remain the dunning engine.
- **No-follow exclusion** is checked on `res.partner.credit_policy_id.do_nothing`,
  the OCA `credit_control_no_follow` policy, so the totals and status agree with
  the OCA policy semantics.
- **TR mutabakat gated on company country** (`company.country_id.code == 'TR'`);
  the form wording cites the Turkish Commercial Code 30-day confirmation rule.
- **Templates are original QWeb** in `report/`; no OCA letter templates are cloned.
- **Cron is opt-in** via the company setting (default off) so existing installs are
  not changed silently; the OCA run lock prevents concurrent runs.
- **Self-contained i18n:** Turkish terms for module name, fields, buttons, menus and
  the mutabakat form are in `i18n/tr.po`.

## Limitations / next

- Automatic level advancement relies on the OCA run engine; the cron creates one
  run per date and does not itself skip levels. The company must have a credit
  policy and `Automatic Payment Reminders` enabled.
- The reminder wizard records the first policy level; finer level selection for
  manual reminders is left to the OCA Credit Control screens.
- No SMS dispatch is sent (CE `sms` templates remain the channel); the Turkish
  neutral-locale strings are present in `i18n/tr.po`.
- The mutabakat form is a print/PDF form; no e-signature or portal acknowledgement.
- Existing shared template DB `complete_tpl_tr` on the validation host was built
  before the current `account` version and fails `account_reports` XML load
  (`account.access_account_report_basic`); fresh-DB `make test` is the accurate
  verification path.
