# Documents - Payroll

Auto-install bridge between Complete Documents HR and Payroll (slice `033-wave-d5-hr-payroll`, section 3.8).

- Dedicated private **Payroll** subfolder inside each employee's Documents folder, protected from deletion.
- Company **Payroll Documents Default Group** setting under Documents -> Settings -> Human Resources.
- Generated Payslip PDFs archived in the private folder with hidden link-view permissions and an employee
  My Drive shortcut.
- Bulk **Send By Email** / **Resend All Payslips** composer wizard.
- Employee Declaration PDF posting with overwrite confirmation dialog.
- **Missing Contact Information** Payroll Dashboard warning.

Dependencies: `documents_hr`, `hr_payroll`. License: AGPL-3.
