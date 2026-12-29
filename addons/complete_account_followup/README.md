# Customer Follow-up (Cari Hesap Takibi)

Original Complete module `complete_account_followup`: partner follow-up totals, an
invoice **Send Reminder** action and batch reminder wizard, a Turkish
**Cari Hesap Mutabakat Formu** (balance confirmation, TTK m. 94) PDF and an optional
daily reminder cron. It is thin on top of the existing OCA
`account_credit_control` engine (policies, levels, runs, letters and emails) and
Complete `account_reports`; it does **not** implement a second dunning engine.

## What ships

| Surface | Where | What it does |
|---|---|---|
| Partner follow-up totals | Partner form **Follow-up** page, **Customer Follow-up** list | Total due, total overdue, overdue invoice count, last reminder date and follow-up status (No Follow-up / Up to date / Overdue). Partners with the `No follow` credit control policy are excluded (total 0, status No Follow-up). |
| Send Reminder (invoice) | Customer invoice form header button and **Action** menu | Opens the reminder wizard for the selected posted customer invoices. |
| Send Reminder (batch) | Partner/invoice **Action** menu, wizard | Previews overdue invoices and amount, sends email reminders (with optional balance confirmation PDF attachment) or prints reminder letters; registers a sent `credit.control.line` per invoice so a second click does not duplicate. |
| Cari Hesap Mutabakat Formu | Partner **Print** menu | Turkish balance confirmation PDF listing open receivable items with TTK m. 94 30-day wording; attached to reminders when the company country is Türkiye. Refused for non-TR companies. |
| Automatic reminders (optional) | Settings > Invoicing > **Automatic payment reminders**, cron | Runs the company credit control policy once per day per company through `credit.control.run` (one run per date, no duplicate lines) and sends ready emails. |

## Dependencies and engine reuse

`account`, `mail`, `account_credit_control` (OCA), `account_reports` (Complete).
The module reuses:

- OCA `credit.control.policy` / `credit.control.policy.level` / `credit.control.run`
  for policy levels, the duplicate-prevention rule (move line × level) and
  `credit.control.line` for last-reminder and invoice reminder counts;
- OCA `credit.control.communication` email templates for the cron channel action;
- Complete `account_reports` `account.report.send` / Customer Statement / Open Items
  where partners need a full statement (the reminder wizard attaches the concise
  reminder PDF and the mutabakat form instead of duplicating statement reports).

## Views and security

- Partner form **Follow-up** page and a **Customer Follow-up** list under
  Invoicing > Customer Follow-up; the list is visible to
  `account.group_account_invoice` and `account.group_account_readonly`.
- Invoice **Send Reminder** button for `account.group_account_invoice`.
- Wizard access for invoicing/readonly/manager groups in `security/ir.access.csv`.
- The mutabakat report is bound to `res.partner` and prints in Turkish on companies
  whose country is Türkiye.

## Tests

```
make test MODULES=complete_account_followup
```

Covers partner totals and no-follow exclusion, the invoice Send Reminder action,
the batch wizard (email, HTML preview, letter attachment, duplicate prevention,
no-overdue error), TR mutabakat HTML/PDF (30-day and TTK wording, attachment,
non-TR refusal), invoice reminder PDF, and the daily cron (one run per date and
level, disabled company skipped).

## Limitations

- The reminder wizard registers a sent credit control line at the first policy
  level of the company's policy; it does not advance levels itself. Level
  advancement runs through the OCA engine (manual `credit.control.run` or the
  optional cron).
- The mutabakat PDF is gated on the company country being Türkiye; it is not a
  digital signature flow.
- No SMS sending is performed; the Turkish reminder strings are available in
  `i18n/tr.po` for the views and PDF.
