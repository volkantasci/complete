# Multi-Company Consolidation (Complete Clean-Room Edition)

Interactive Owl 3 consolidated financial statements (**Balance Sheet**, **Profit and Loss**,
**Trial Balance**, and **General Ledger**) built on Odoo 20 Community accounting primitives,
featuring configurable **Horizontal Groups** (`By Company`, `Ledger`, and custom relational rules),
SQL **Cumulative Translation Adjustment (CTA)** across closing, historical, and period-average
exchange rates, cross-company account code merging preserving subsidiary-only accounts,
12-decimal `consolidation_rate` audit drill-down, loop-free inter-company invoice-to-bill
automation, XLSX/PDF exports, full dark theme, and responsive mobile layout.

## Menu path

All four consolidated statements are reachable from **Accounting > Reporting > Consolidation**
(`complete_consolidation.menu_consolidation`): Balance Sheet, Profit and Loss, Trial Balance and
General Ledger. They keep their standard report names but live in this dedicated submenu, so no
name is duplicated under Statement Reports or Ledgers. The same submenu carries **Horizontal
Groups** (accounting administrators) and reuses the standard **Multi-Ledger** configuration
(Accounting > Configuration > Accounting > Multi-Ledger) to assign journals to ledgers through
`journal_group_id`; the report options then filter by ledger or column-slice by ledger. The
legacy inactive `Audit Reports` folder was removed.

License: AGPL-3.0-only.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/consolidation/`:

![Balance Sheet (Dark)](../../docs/assets/consolidation/01-balance-sheet-dark.png)

![Balance Sheet (Mobile)](../../docs/assets/consolidation/01-balance-sheet.mobile.png)

![Balance Sheet](../../docs/assets/consolidation/01-balance-sheet.png)

![Profit And Loss](../../docs/assets/consolidation/02-profit-and-loss.png)

![Trial Balance](../../docs/assets/consolidation/03-trial-balance.png)

![Consolidation Options](../../docs/assets/consolidation/04-consolidation-options.png)

![Accounting Dashboard](../../docs/assets/consolidation/05-accounting-dashboard.png)
