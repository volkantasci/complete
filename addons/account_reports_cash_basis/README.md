# Accounting Reports - Cash Basis

Adds a dynamic **Cash Basis** option to `account.report` without generating
permanent database entries.

When toggled on for supported financial statements (Balance Sheet, Profit and
Loss, Executive Summary, General Ledger, Trial Balance), transaction-scoped
`ON COMMIT DROP` PostgreSQL temporary tables prorate reconciled receivable and
payable moves by their matched settlement ratios using `GREATEST(line.date,
counterpart.date)`, while leaving bank/cash journals and non-AR/AP entries
unchanged. Analytic lines are prorated alongside move lines.

## Screenshots

- ![Profit and Loss (Cash Basis)](../../docs/assets/account_reports_cash_basis/01-profit-and-loss-cash-basis.png)

## License

`AGPL-3.0-only`
