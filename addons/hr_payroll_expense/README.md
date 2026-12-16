# hr_payroll_expense

Expense reimbursement through payslips: employees set the Paid By mode of
an expense to **Employee (Payslip)**, the expense is flagged *Reimburse In
Next Payslip*, and the next computed payslip picks it up automatically.

## Scope

- `hr.expense`: new `Employee (Payslip)` payment mode, *Reimburse In Next
  Payslip* flag, payslip link, editing lock while attached, state sync
  (approved / posted / paid) from the payslip, remove-from-payslip and
  open-payslip actions.
- `hr.payslip`: expense linking on compute, expense input lines, Expenses
  smart button, detach on cancel / reset to draft.
- `product.template`: `Payroll Salary Rules` mapping restricted to
  payslip-input rules computed from an input value, with a validation
  constraint.
- `account.move`: automatic reconciliation of expense liability lines
  against the payslip entry on posting; unlink detaches payslip links.
- Register Payment wizard: warning banner preventing double reimbursement
  of bills already paid through a payslip.

## Tests

```
make test MODULES=hr_payroll_expense
```
