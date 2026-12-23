# Accounting Bank Matching (`account_accountant`)

Standalone clean-room Odoo 20.0 Bank Matching workspace built directly on
persistent `account.bank.statement.line`, `account.bank.statement`,
`account.move`, `account.move.line`, `account.journal`, and
`account.reconcile.model` records.

- **Auto-matching:** reference-word candidate selection with partner preference, overlapping-word
  ambiguity protection, partner-scoped matching rules (old-first / new-first order plus tolerance),
  and full-reconciliation partner propagation to the liquidity line.
- **Statement-line editing:** hash-protected edits, suspense-only edits requiring an account
  change, dialog focus targeting (balance, account, taxes, analytic distribution), footer
  Save/Discard/Delete with Q/X/D hotkeys, and the delete-reconciled-line workspace action.
- **Cleanup and lookups:** company-scoped partner lookup from account numbers and unused bank
  account deletion guarded by moves, payments, company accounts, and matching account numbers.
- **Configuration and widgets:** empty-journal auto-reconciliation action, fiscal-year cache
  invalidation, basic-user fiscal-year read access, outstanding credits/debits widget showing
  saved draft invoices with matching statement lines, product-column auto-reveal on invoice lines,
  predictive product label handling, and the group-sensitive bank dashboard Balance link.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/account_accountant/`:

![Accounting Dashboard](../../docs/assets/account_accountant/01-accounting-dashboard.png)

![Accounting Dashboard (Mobile)](../../docs/assets/account_accountant/01-accounting-dashboard.mobile.png)

![Bank Matching Kanban (Dark)](../../docs/assets/account_accountant/02-bank-matching-kanban-dark.png)

![Bank Matching Kanban (Mobile)](../../docs/assets/account_accountant/02-bank-matching-kanban.mobile.png)

![Bank Matching Kanban](../../docs/assets/account_accountant/02-bank-matching-kanban.png)

![Reconcile Dialog](../../docs/assets/account_accountant/03-reconcile-dialog.png)

![Statement List PDF](../../docs/assets/account_accountant/04-statement-list-pdf.png)

![Edit Line Dialog](../../docs/assets/account_accountant/05-edit-line-dialog.png)

![Edit Line Suspense Dialog](../../docs/assets/account_accountant/06-edit-line-suspense-dialog.png)
