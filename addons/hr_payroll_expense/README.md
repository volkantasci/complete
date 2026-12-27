# hr_payroll_expense

Expense reimbursement through payslips: employees set the Paid By mode of
an expense to **Employee (Payslip)**, the expense is flagged *Reimburse In
Next Payslip*, and the next computed payslip picks it up automatically.

## Scope

- `hr.expense`: new `Employee (Payslip)` payment mode, *Reimburse In Next
  Payslip* flag, payslip link, editing lock while attached, state sync
  (approved / posted / paid) from the payslip, remove-from-payslip and
  open-payslip actions.
- Expense flow: an approved or posted payslip-mode expense with the refund
  flag links at once to the employee's earliest matching draft payslip (same
  company, structure carrying a salary rule of the product, ordered by period
  start then id); when no matching draft exists it stays pending. Writing the
  amount, currency, quantity, product, employee, payment mode, refund flag or
  state re-syncs draft links and refreshes the inputs of previously and newly
  linked draft payslips; validated or paid payslips keep their link.
- **Remove from Payslip** clears both the link and the refund flag and
  refreshes the previous payslip input, so the expense is not fetched again
  until reported once more. **Refuse** releases only draft payslips (their
  inputs are refreshed) while validated or paid payslips keep the expense;
  the refund flag is cleared in every case.
- `hr.payslip`: a new draft payslip links pending approved expenses and
  builds their inputs; resetting a payslip to draft re-links pending expenses
  and updates inputs; **Compute** re-links pending expenses before computing;
  **Cancel** detaches linked expenses as before. The **Expenses** smart button
  lists the payslip's linked expenses.
- Expense form: the two **Split** buttons stay hidden when the expense is
  refunded in a payslip, on top of their base visibility conditions.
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
