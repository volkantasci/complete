# pos self prep display

Self-order bridge for the Preparation Display: cancellation guard, stand colour tints and kiosk paper alerts.

- **Dependencies:** `pos_self_order`, `pos_enterprise`
- **Auto-Install:** Yes
- **License:** AGPL-3

## Scope

- Blocks online cancellation of self-orders whose preparation lines are already routed to a display.
- Colour-codes self-order cards from `table_stand_number` and relays kiosk out-of-paper status over the bus as `PAPER_STATUS`, persisted through `change_paper_status` and dismissable from the Preparation Display navbar **Alert** control.

## Tests

```
make test MODULES=pos_self_order_preparation_display
```
