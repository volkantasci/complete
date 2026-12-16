# Payroll - Attendance

Auto-install bridge between Complete Payroll and Attendances (slice `033-wave-d5-hr-payroll`, section 3.4).

- **Payroll Options** (`category_options_ids`) on Attendance records carrying Premium Pay categories.
- **Attendance Based** flag on employees and contract versions (System / HR Manager / Payroll Assistant).
- **Attendances** smart button on payslips and **Payslip** link on attendances.
- Start Pay Run warnings for unapproved draft attendances of attendance-based employees.
- Time rules propagate premium pay categories onto generated attendance intervals.
- Seeds the Payroll Dashboard warning `hr_payroll_warning_attendance_discrepancies`.

Dependencies: `hr_attendance_gantt`, `hr_holidays_attendance`, `hr_payroll`. License: AGPL-3.
