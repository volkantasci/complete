# Inventory Enterprise (`stock_enterprise`)

Clean-room warehouse analytics and transfer mapping for Complete Inventory.

- **Dependencies:** `stock`, `web_cohort`, `web_map`
- **Auto-Install:** Yes (when `stock` is installed; `application: False`)
- **License:** AGPL-3

## Capabilities

- **Warehouse Analysis Report:** A read-only performance report built from completed transfer moves of storable products, exposing completion time, delay in days, cycle time in days, late and backorder flags, operation direction, operation type, partner, product category, quantity, and company. Search filters cover done transfers, done deliveries, done receipts, and a monthly completion-date period.
- **Analysis Views:** Line graph and pivot views for average cycle time and delay by operation type and product category, a daily churn cohort view from transfer creation to completion, a read-only list, and a two-column detail form. The **Performance** menu entry lives under Inventory Reporting for administrators in debug mode.
- **Transfers Map:** A `map` view on transfers (anchored on the transfer contact) added to all standard transfer window actions. Shared partner markers open a scrollable pop-up that lists every transfer at that location with its reference, scheduled date, **Open** button, and external **Navigate to** link, with dedicated light and dark styling and compact mobile sizing.
- **Stock Moves View:** A read-only move list showing date, reference, product, company, demand, and unit for reporting.
- **Confirmation Setting Extension:** Adds a **Whatsapp** choice to the stock text confirmation selector and a guarded WhatsApp confirmation option in Inventory Settings; the option only becomes usable when the separate WhatsApp Stock module is available, so saving Settings never fails when that module is absent.

## Notes

- No external tokens, paid services, or AI integrations are required.
- The report and map rely on standard geolocation fields on contacts and on the shipped `web_map` and `web_cohort` frameworks.

## Tests

```
make test MODULES=stock_enterprise
```

In a guarded session use the podman command described in the [isolation guide](../../docs/isolation.md).

## Screenshots

- [Warehouse Analysis](../../docs/assets/stock_enterprise/warehouse_analysis.png)
- [Transfers Map View](../../docs/assets/stock_enterprise/transfers_map.png)
