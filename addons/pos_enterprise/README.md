# Point of Sale Enterprise (`pos_enterprise`)

Core Point of Sale Enterprise foundation and Preparation Display engine.
Depends on [`web_enterprise`](../web_enterprise/README.md) and `point_of_sale`,
and installs itself automatically (`auto_install`) when both are present.

## Provides

- Preparation Displays (`pos.prep.display`) with Kanban, List, Form, and Search
  views, automatic order routing by linked POS configurations and product
  categories, and a Reset Preparation Display wizard.
- Sequence-ordered Preparation Stages (`pos.prep.stage`) with color and alert
  timer configuration.
- Stored prep stages, tick state, barcode associations, and completion time on
  `pos.prep.line` / `pos.prep.order`, plus Preparation Time and Service Time on
  POS order lines and average times on POS orders. Two-stage displays record
  only the preparation time (no service time); completion time is recomputed
  from the linked POS order lines' clamped preparation and service times after
  each batch of stage moves. Display average time and completed-order metrics
  only consider POS orders from the display's linked configurations (all
  configurations when none are linked), and a display with no linked
  configuration still serves its screen URL without a configuration identifier.
- A standalone preparation display web app at `/pos_preparation_display/web/`
  with a light/dark theme switch, stage tabs, sidebar filters, recall history,
  and zoom controls.
- The hourly Preparation Time report (`preparation.time.report`), the
  POS Order Status Screen integration hooks, and the daily cleanup job for
  preparation orders older than 24 hours.
- Preparation sync context: a POS order sent to preparation keeps the
  `preparation` and `silent` sync flags on its local state and merges them into
  subsequent sync contexts until the order sync completes; order-line product
  attributes are grouped by attribute definition on the preparation display.
- `duration_time` field widget/formatter, POS Order form and list columns, a
  read-only printer usage guard, and POS + Customer Display dark stylesheets
  with a Burger Menu light/dark toggle.

## Dependencies

`web_enterprise`, `point_of_sale`. Optional restaurant, tracking, self-order,
online-payment and notification modules build on this module.

## Screenshots

- [Preparation Display Kanban](../../docs/assets/pos_enterprise/preparation_display_kanban.png)
- [Live Preparation Display (Light)](../../docs/assets/pos_enterprise/preparation_display_live.png)
- [Live Preparation Display (Dark)](../../docs/assets/pos_enterprise/preparation_display_dark.png)
- [Mobile Preparation Display](../../docs/assets/pos_enterprise/preparation_display.mobile.png)
