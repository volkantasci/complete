# Account Transfers (`account_transfer`)

Clean-room automated periodic balance redistribution engine for Complete Accounting.

- **Dependencies:** `account_accountant`
- **Auto-Install:** No (`application: False`)
- **License:** AGPL-3

## Capabilities

- Defines **Transfer Models** (`account.transfer.model`) and weighted **Destination Lines** (`account.transfer.model.line`) with Monthly, Quarterly, and Yearly schedules, interactive `account.move.line` **Conditions** domain filtering, and a daily scheduled action (`ir_cron_auto_transfer`) running over all **In Progress** models.
- Computes balanced period-end draft journal entries (`<Model>: <start> --> <end>`) up to `min(today, date_stop)` plus the active open period, absorbing rounding residuals on the final destination line, updating draft entries idempotently in place, preserving already-posted entries, and respecting global fiscal-year and hard lock dates.
- Enforces strict validation guards (required unique non-off-balance destination accounts, `0 < total_percent <= 100`, no taxes on generated transfer lines, unlink protection when transfers exist, and automatic disabling on archive).
- Aligns the effective start date to the configured frequency grid (monthly, quarterly, yearly) when a fiscal-year or hard lock date is later than the model start date, using the highest lock date.

## Screenshots

![Automated Transfer Models list](../../docs/assets/account_transfer/19-transfer-models-list.png)

![Automated Transfer Model form](../../docs/assets/account_transfer/20-transfer-model-form.png)

![Generated Transfer Journal Entry](../../docs/assets/account_transfer/21-transfer-generated-move.png)

![Automated Transfer Model form on Mobile](../../docs/assets/account_transfer/28-mobile-transfer-form.png)
