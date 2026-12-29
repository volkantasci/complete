# Documents - Payroll

Auto-install bridge between Complete Documents HR and Payroll (slice `033-wave-d5-hr-payroll`, section 3.8).

- Dedicated private **Payroll** subfolder inside each employee's Documents folder, protected from deletion.
- Company **Payroll Documents Default Group** setting under Documents -> Settings -> Human Resources.
- Validated/paid payslips are archived automatically as generated PDFs in the private folder with hidden link-view permissions and an employee My Drive shortcut; draft payslips produce no document.
- Bulk **Send By Email** / **Resend All Payslips** composer wizard: requires the payroll user group, warns when employees have no work or private email, only offers validated/paid payslips, renders the body per employee language, queues one standalone mail per employee, and logs a note on each payslip chatter.
- Employee Declaration PDF posting with overwrite confirmation dialog.
- **Missing Contact Information** Payroll Dashboard warning.

Dependencies: `documents_hr`, `hr_payroll`. License: AGPL-3.
