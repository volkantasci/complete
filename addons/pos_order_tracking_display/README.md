# PoS Order Tracking Customer Display

Public customer-facing pickup readiness board opened from a Preparation Display Kanban card.

- **Dependencies:** `pos_enterprise`, `pos_self_order`
- **Auto-Install:** Yes
- **License:** AGPL-3

## Scope

- Adds the secondary **Order Status Screen** Kanban button and `open_customer_display` action.
- Exposes token-gated public routes `/pos-order-tracking/` and `/pos-order-tracking/get_orders` (HTTP 404 for missing or mismatched tokens).
- Renders a standalone Owl 3 board with **Almost there** and **Ready** columns in landscape and a stacked **Ready** above **Almost there** layout in portrait, refreshed over the bus and auto-cleared after `clear_time_interval` minutes when enabled.

## Tests

```
make test MODULES=pos_order_tracking_display
```

## Screenshots

- [Customer Order Tracking Display](../../docs/assets/pos_order_tracking_display/order_tracking_display.png)
- [Mobile Order Tracking Display](../../docs/assets/pos_order_tracking_display/order_tracking_display.mobile.png)
