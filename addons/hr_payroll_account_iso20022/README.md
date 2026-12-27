# SEPA Payments for Payroll

Generate SEPA ISO 20022 `pain.001` salary payment files from validated payslips and pay runs.

## Features

- Adds **SEPA** as an export mode on the Payroll Payment Report wizard.
- Validates the bank journal IBAN and every employee IBAN before export.
- Supports `Standard`, `High`, and `SCT (Instant Credit Transfer)` priorities.
- Uses the latest payslip accounting date (the stored accounting date or its
  default rule) for the payment execution date and file reference when the
  wizard's payment date is left at its default; an explicitly chosen date is
  kept.
- Exports `pain.001.001.03` or `pain.001.001.09` XML through Complete's
  `account_iso20022` engine, tagged with the `SALA` category purpose.
- Stores a unique UETR on each payslip and attaches the generated payment file
  to the pay run and its payslips.
- Seeds the **Missing country on employee address** payroll warning.
- Resets SEPA export formats back to CSV when the module is uninstalled.

## Dependencies

- `hr_payroll`
- `hr_payroll_account`
- `account_iso20022`
