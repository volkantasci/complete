# hr_payroll_account

Payroll Accounting bridge: turns computed payslips into balanced journal
entries on a salary journal, per payslip or as one consolidated batch entry
per pay run.

## Scope

- Salary journal on the pay structure, debit/credit accounts, account tags,
  analytic distribution and net-exclusion flags on salary rules.
- Journal entry builder on payslips (accounting date, journal entry link and
  status), with a Preview of Journal Entry wizard that shows the exact
  balanced debit/credit lines without persisting anything.
- Batch mode (company setting **Anonymize Journal Entries / Batch Payroll
  Journal Items**): one consolidated entry per pay run merging identical
  account buckets; rounding and configuration imbalances post to the salary
  journal default account as an Adjustment Entry.
- Guards: a journal referenced by a pay structure cannot be deleted, and a
  payslip whose journal entry is already posted cannot be cancelled.

## Accounting convention

Each payslip line posts to the account configured on its salary rule.
Positive amounts land on the debit side of a debit account (or the credit
side of a credit account); negative amounts flip to the opposite side, so
withheld deductions (negative amounts) credit their liability accounts.
Rules with both accounts configured post a balanced pair of lines.

## Tests

```
make test MODULES=hr_payroll_account
```
