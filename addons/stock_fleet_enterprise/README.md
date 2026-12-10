# Stock Transport Enterprise (`stock_fleet_enterprise`)

Auto-installed bridge (`auto_install: True`) linking **Map View** (`web_map`), **Gantt View** (`web_gantt`), and **Stock Transport** (`stock_fleet`).

- **Dependencies:** `web_map`, `web_gantt`, `stock_fleet`
- **License:** AGPL-3

## Capabilities

- Adds the week-scale **Dispatches** Gantt timeline to Batch Transfers (light and dark mode) with vehicle-colored batch pills, a bottom **Total** bar row, and single-field `dock_id` / `user_id` grouping that retains empty rows observed within the trailing 30-day window.
- Provides the simplified **Plan Batch** dialog launched from Gantt pill editing with the **Detailed Operations** tab placed first, date-range selector, read-only **Vehicle Category**, and direct **Map** button.
- Scopes `action_picking_map_view()` strictly to the batch's `picking_ids` using `routing="optimized"` with OpenStreetMap stop ordering and no optional routing-token upsell notice (`hide_routing_notice=True`), and restores baseline view modes via `uninstall_hook`.

## Screenshots

![Batch Transfers Dispatches Gantt timeline (desktop light)](../../docs/assets/stock_fleet_enterprise/18-batch-transfers-dispatch-gantt.png)

![Batch Transfer Plan Batch modal launched from Dispatches Gantt](../../docs/assets/stock_fleet_enterprise/19-batch-transfer-plan-modal.png)

![Batch Transfer optimized Map stop view without routing-token upsell banner](../../docs/assets/stock_fleet_enterprise/20-batch-transfer-map-view.png)

![Batch Transfers Dispatches Gantt timeline (desktop dark)](../../docs/assets/stock_fleet_enterprise/23-batch-transfers-dispatch-gantt.dark.png)
