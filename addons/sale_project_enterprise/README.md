# Sale Project Enterprise (`sale_project_enterprise`)

Clean-room profitability grid styling layering color-coded financial margin semantics onto Analytic Reporting and Project Gross Margin grids.

- **Dependencies:** `sale_project`, `analytic_enterprise`
- **Auto-Install:** Yes (`['sale_project']`, `application: False`)
- **License:** AGPL-3

## Capabilities

- Introduces the `margin_analytic_line_grid` view (`CompleteMarginAnalyticGridController` / `Renderer`) on **Project -> Reporting -> Margins** grouped by project/analytic account and billable classification.
- Highlights positive section totals and grand-total badges in green (`text-bg-success`), negative section totals in red (`text-bg-danger`), and neutral zero/detail leaf cells without visual noise.

## Screenshots

![Project Gross Margin Analytic Grid](../../docs/assets/sale_project_enterprise/19-sale-project-margin-grid.png)
