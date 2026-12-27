# Payroll - Attendance

Auto-install bridge between Complete Payroll and Attendances (slice `033-wave-d5-hr-payroll`, section 3.4).

- **Payroll Options** (`category_options_ids`) on Attendance records carrying Premium Pay categories.
- **Attendance Based** flag on employees and contract versions (System / HR Manager / Payroll Assistant).
- **has_attendance_worked_time()** on contract versions: true when the version's worked time comes from recorded attendances (the attendance-based flag).
- **Attendances** smart button on payslips and **Payslip** link on attendances.
- Start Pay Run **Attendances to Review** warning selects versions whose worked time is not driven by recorded attendance (the negative of `has_attendance_worked_time()`); it lists draft or open attendances overlapping the pay run period, keeps its body and offers the **Record Time** action.
- Payslip attendance counts and linkage are built in one grouped pass per employee over validated attendances whose check-in day falls inside the payslip period, with the same result as the per-payslip period search.
- Time rules propagate premium pay categories onto generated attendance intervals.
- Seeds the Payroll Dashboard warning `hr_payroll_warning_attendance_discrepancies`.

Dependencies: `hr_attendance_gantt`, `hr_holidays_attendance`, `hr_payroll`. License: AGPL-3.
