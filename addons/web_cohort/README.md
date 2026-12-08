# Web Cohort (`web_cohort`)

Clean-room AGPL-3.0-only Cohort View framework for Odoo 20 Community.

Provides `<cohort>` view type registration (`ir.ui.view`, `ir.actions.act_window.view`),
architecture validation, server-side 16-period retention and churn aggregation
(`get_cohort_data`), `.xlsx` export (`/web/cohort/export`), lazy-loaded Owl 3
heatmap renderer with **Measures** and **Interval** selectors, row drilldown,
sample data support, dark theme parity, and mobile horizontal scrolling.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/cohort_map/`:

![Cohort Retention](../../docs/assets/cohort_map/01-cohort-retention.png)

![Cohort Retention (Dark)](../../docs/assets/cohort_map/01-cohort-retention-dark.png)

![Cohort Retention (Mobile)](../../docs/assets/cohort_map/01-cohort-retention.mobile.png)
