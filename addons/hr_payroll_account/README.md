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
- Accounting date rule: a normal payslip defaults to the last day of its
  period month, a refund payslip to its creation day and a correction payslip
  to the validation day; a date chosen by the user wins and survives later
  recomputation. Journal entries group payslips by journal and accounting
  date.
- Batch mode (company setting **Anonymize Journal Entries / Batch Payroll
  Journal Items**): payslips sharing a journal and accounting date get one
  consolidated entry merging identical account buckets; payslips with
  different accounting dates get separate entries. Rounding and configuration
  imbalances post to the salary journal default account as an Adjustment
  Entry.
- **Validate** is officer-only in the payroll-accounting payslip form view.
- **No Journal** warning checks the structure's salary journal in the
  payslip's own company, so a user working in another session company no
  longer gets a false warning.
- Chart template loading creates or reuses the `SLR` salary journal and
  configures the salary journal and default rule accounts of the country's
  structures, archived ones included, for the installed company.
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

The SEPA latest-date behavior is covered by
`make test MODULES=hr_payroll_account_iso20022`.
