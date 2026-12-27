# Payroll (hr_payroll)

Core Payroll application for Complete, built on Odoo 20 Community models
(employee versions, work entry types, time off) and the shipped Time Off Gantt
module.

## Features

- Pay structures, structure types, salary rules, rule categories, input sections,
  effective-dated rule parameters, and a salary benefits registry.
- Multi-round payslip computation with a shared evaluation local dictionary,
  input-value conditions and amounts, Python rules, chronological batch layers,
  and year-to-date accumulation.
- Payslips with worked days, inputs, computation lines, correction and refund
  flows, validation warnings, bank payout data, and QWeb PDF reports.
- Pay runs with member payslips, state transitions, payment report export,
  batch PDF generation, and scheduled auto-post support.
- Payslip adjustments (recurring and fixed-total), bulk generation wizard, and
  automatic payment tracking.
- Payroll Dashboard with role-scoped warning cards, snoozing, and Pay Run cards.
- Headcount snapshot report, employee declarations, private payslip actions,
  and lifecycle hooks that manage the Community departure access right.
- Owl 3 dashboard, payroll field widgets, Payroll Time Off Gantt view class,
  light and dark stylesheets, and mobile-friendly layout rules.

## Payroll lifecycle, data reload and UI hooks (batch 044)

- Officer-only guards on cancelling, resetting to draft and marking a validated
  or paid payslip unpaid; resetting a validated payslip or pay run goes through
  the cancel route before regenerating worked days and lines.
- Paid payslips cannot be sent off-cycle.
- Payslip line totals are rounded to the payslip currency; company-executive
  (Business Leader) employees are paid their full salary.
- Hash-gated payroll data reload with a manager-only manual reset; warning seed
  records (Employee Not In Payrun, Salary Attachment Created, Duplicate Payslips,
  Payslip period mismatch with **Update Payslip**) and manager-only Reset
  banners with Reset buttons on salary rule, rule parameter and work-entry-type
  forms.
- Salary adjustment protections: typed-input check, draft-input rebuild on
  adjustment write, give-back of adjustment payments when leaving the paid state
  and re-record on a direct re-pay, `action_close_and_unlink` (used by the
  employee form adjustment list and by the plain delete path for running rows),
  import rule-by-name through the real `load()` (resolved rows by id, ambiguous
  rows through the standard name import) and the multi-employee generation
  wizard opened from the adjustment list **New** button.
- **Payslip form controller (R20/W2):** opening a new payslip with an employee
  pre-filled saves and computes it at once; a draft, non-credit-note payslip
  with an employee auto-computes when the employee, contract version, structure
  or period changes, when an input changes and when a worked-days line changes
  (worked-days recompute silently). A confirmation dialog appears before a
  recompute would discard manually modified computation lines — declining it
  restores the values last saved on the server. The cog menu carries the
  **Compute** item, and the server logs input edits (form adds, changes and
  removals and the input wizard) in the chatter (`payslip_form_auto_compute` /
  `payslip_log_input_changes`). Hand edits on computation lines set the
  `manually_modified` line flag and the payslip `edited` flag, which protects an
  edited draft from version/rule/wage draft refreshes; the same flags feed the
  W2 confirmation dialog. The payslip report omits the worked-days table for
  Business Leader (company-executive) payslips, and the auto-post pay-run cron
  iterates the allowed companies using each structure type's default structure,
  skipping companies without one.
- **Salary-rule picker (R42/A20):** an editable dropdown showing the rule name
  in bold and the rule instructions underneath in muted text (max 24 rem). It is
  used by payslip inputs, the input wizard, adjustment lines and payroll
  analysis lists.
- **Pay-run breadcrumb rename (R42/A57):** on the pay-run workspace a pencil
  appears on hover next to the pay-run name; clicking it turns the name into an
  inline input (text selected, 12 rem min-width). Enter or blur saves a non-empty
  changed name and refreshes the workspace, Escape cancels; the control is hidden
  on the small mobile layout and inside dialogs.
- **Version-change dialog (R45/A28-A29):** a **New Version** button on the
  employee form header and on the contract-version form opens a dialog with
  Next Period / Current Version / Specific Date choices, the affected-payslip
  count and **Apply** / **Discard**; **Apply** stays visible but is disabled when
  Specific Date is selected without a date. The
  `action_create_version_from_update` server action refuses a missing effective
  date with a user error.
- **Payslip adjustments** move under Payslips; the adjustment list **New**
  opens the multi-employee generation wizard and the employee form adjustment
  creation passes the structure type context.

## Dependencies

Community `mail` and `html_editor`, plus Complete `hr_holidays_gantt`.

## Menus

The Payroll app exposes Dashboard, Employees, Time Offs, Payslips, Reporting,
and Configuration menus under `hr_payroll.menu_hr_payroll_root`.

## Configuration

Open **Payroll -> Configuration -> Settings** to configure notice periods, the
year-to-date reset date, the first pay run date, payslip sending trigger,
payroll closing date, SEPA payments toggle, and the deferred time off
responsible.

## Tests

The module ships install checks and backend tests covering the dependency graph,
computation engine, pay run lifecycle, adjustment flows, dashboard warnings,
headcount, role isolation, and the batch 044 payroll delta (lifecycle guards,
version-change dialog, warnings, salary-rule picker data, search filters).

An on-demand screenshot suite (`tests/test_screens.py`) is skipped unless
`R1044_SCREENS=1` is set; run it with a fresh database and
`--screenshots <dir> --test-tags hr_payroll_screens` to regenerate the
screenshots listed below.

## License

AGPL-3.0-only. Copyright 2026 Complete contributors.

## Screenshots

Baseline:

- [Payroll Dashboard](../../docs/assets/hr_payroll/dashboard.png)
- [Pay Runs](../../docs/assets/hr_payroll/pay_runs.png)
- [Payslips List](../../docs/assets/hr_payroll/payslips_list.png)
- [Payroll Settings](../../docs/assets/hr_payroll/settings.png)

Batch 044 captures (guarded `hr_payroll_screens` run, fresh database):

- [Pay Runs kanban](../../docs/assets/hr_payroll/01-pay-runs-kanban.png)
- [Pay-run workspace — rename pencil on focus](../../docs/assets/hr_payroll/02-payrun-workspace-rename-hover.png)
- [Pay-run workspace — inline rename input](../../docs/assets/hr_payroll/02b-payrun-workspace-rename-input.png)
- [Payslips list](../../docs/assets/hr_payroll/04-payslips-list.png)
- [Payslip adjustments list](../../docs/assets/hr_payroll/06-payslip-adjustments-list.png)
- [Payslip form — reset banner on a modified salary rule](../../docs/assets/hr_payroll/09-salary-rule-reset-banner.png)
- [Adjustments — New generation wizard](../../docs/assets/hr_payroll/11-adjustments-new-wizard.png)
- [Payslip form — draft](../../docs/assets/hr_payroll/22-payslip-form-draft.png) ([mobile](../../docs/assets/hr_payroll/22-payslip-form-draft.mobile.png))
- [Payslip form — cog menu with Compute](../../docs/assets/hr_payroll/23-payslip-form-cog-menu.png)
- [Payslip form — Other Info](../../docs/assets/hr_payroll/25-payslip-form-other-info.png)
- [Adjustment form](../../docs/assets/hr_payroll/27-adjustment-form.png)
- [Adjustment form — salary-rule picker dropdown](../../docs/assets/hr_payroll/27b-adjustment-rule-picker.png)
- [Payslip form — dark](../../docs/assets/hr_payroll/35-payslip-form-validated-dark.png)
- [Pay Runs dark](../../docs/assets/hr_payroll/36-pay-runs-dark.png)
- [Payslips list dark](../../docs/assets/hr_payroll/39-payslips-list-dark.png)
