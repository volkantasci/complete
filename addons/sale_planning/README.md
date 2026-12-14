# Sale Planning (`sale_planning`)

Clean-room sales-to-planning engine generating unscheduled shifts from confirmed service Sales Orders, tracking sold vs. planned hours, and guarding against cancelled orders.

- **Dependencies:** `sale_management`, `sale_service`, `planning`
- **Auto-Install:** Yes (`['sale_management', 'planning']`, `application: False`, `uninstall_hook: uninstall_hook`)
- **License:** AGPL-3

## Capabilities

- Adds **Plan Services** and default **Role** configuration on sellable service products, automatically creating a single unscheduled remainder shift per confirmed plannable sales order line and maintaining the single-remainder invariant as shifts are scheduled or copied.
- Adds **To Plan** and **Planned** smart buttons on confirmed Sales Orders, **Planning** smart buttons on Contacts, **Sales Order** stat buttons and **My Customers** filters on Planning shifts, and **Schedule -> By Sales Order** with sold-hours capacity bars.
- Deletes unscheduled shifts on order cancellation while flagging already-scheduled employee shifts with a red Gantt corner triangle, an inline amber warning icon on the shift form, and a danger toast guard on Auto Plan.

## Screenshots

![Service Product Form Plan Services](../../docs/assets/sale_planning/15-product-service-plan-services.png)

![Confirmed Sales Order To Plan and Planned Buttons](../../docs/assets/sale_planning/16-sale-order-planning-buttons.png)

![Planning Schedule by Sales Order Gantt](../../docs/assets/sale_planning/17-planning-by-sales-order-gantt.png)

![Shift Form Cancelled Sales Order Warning](../../docs/assets/sale_planning/18-planning-shift-cancelled-so-warning.png)
