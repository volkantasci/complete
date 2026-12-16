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
headcount, and role isolation.

## License

AGPL-3.0-only. Copyright 2026 Complete contributors.

## Screenshots

- [Payroll Dashboard](../../docs/assets/hr_payroll/dashboard.png)
- [Pay Runs](../../docs/assets/hr_payroll/pay_runs.png)
- [Payslips List](../../docs/assets/hr_payroll/payslips_list.png)
- [Payroll Settings](../../docs/assets/hr_payroll/settings.png)
