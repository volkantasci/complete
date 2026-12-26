# Master Production Schedule (`mrp_mps`)

Interactive period-based planning workspace for Complete (Odoo 20 Community).

## Features

- Period grid showing starting inventory, direct and indirect demand forecasts, replenishment and forecasted stock.
- Multi-level BoM demand propagation with batch-size rounding and minimum replenishment floors. Indirect-demand and phantom-kit component ratios convert BoM quantities from the BoM unit into the schedule product unit without intermediate rounding; grid values keep their baseline rounding.
- Manual forecast and replenishment overrides with reset.
- Automated daily replenishment cron and manual lead-time ordering.
- Schedule dates (procurement deadline, indirect-demand floor and first-period forecast) follow the user's local date rather than the server date.
- Zero quantities render muted in the grid only while the cell is not focused; a focused forecast or replenish input shows the normal foreground colour.
- Suggest Forecasted Demand wizard and Actual Replenishment drill-downs.
- Excel import template for bulk schedules.

## License

AGPL-3.0-only. Copyright 2026 Complete contributors.

## Screenshots

- [Master Production Schedule Grid](../../docs/assets/mrp_mps/mps_grid.png)
- [Focused Zero Replenish Cell](../../docs/assets/mrp_mps/mps_zero_focus.png)
- [Master Production Schedule Grid — Dark](../../docs/assets/mrp_mps/mps_grid.dark.png)
- [Focused Zero Replenish Cell — Dark](../../docs/assets/mrp_mps/mps_zero_focus.dark.png)
- [Manufacturing Settings — MPS](../../docs/assets/mrp_mps/mps_settings.png)
- [Mobile MPS Grid](../../docs/assets/mrp_mps/mps_grid.mobile.png)
