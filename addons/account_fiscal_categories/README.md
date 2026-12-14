# Account Fiscal Report (`account_fiscal_categories`)

Auto-installed clean-room Fiscal Categories, dated Fiscal Rates, and interactive **Fiscal Report** engine for Complete Accounting Reports.

- **Dependencies:** `account_reports`
- **Auto-Install:** Yes (`application: False`)
- **License:** AGPL-3

## Capabilities

- Introduces **Fiscal Categories** (`account.fiscal.category` with unique `code` and multi-company rules) and dated **Fiscal Rates (%)** (`account.account.fiscal.rate`) on asset, expense, and income accounts (automatically clearing the category when an account switches to another internal group).
- Implements the interactive **Fiscal Report** (`account.fiscal.report.handler`) opening on the previous financial year with 100.00% default deductibility for unrated accounts, multi-rate slice splitting, clickable multi-rate warning banner, three-level Category -> Account -> Rate unfolding, consistent currency and 2-decimal percentage formatting, and leaf caret actions (**General Ledger** and **Journal Items**).
- Seeds the **Meal expense adjustments** audit check template under Complete's Operating Expenses cycle and preserves user assignments across chart template reloads.

## Screenshots

![Fiscal Category compact form](../../docs/assets/account_fiscal_categories/15-fiscal-category-form.png)

![Account Form Fiscal Rates tab](../../docs/assets/account_fiscal_categories/16-fiscal-account-rates.png)

![Fiscal Report with multi-rate banner and unfolded hierarchy](../../docs/assets/account_fiscal_categories/17-fiscal-report-overview.png)

![Fiscal Report leaf caret menu](../../docs/assets/account_fiscal_categories/18-fiscal-report-caret-menu.png)

![Fiscal Report in Dark Mode](../../docs/assets/account_fiscal_categories/25-dark-fiscal-report.png)
