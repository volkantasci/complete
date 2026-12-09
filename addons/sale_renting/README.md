# Rental (`sale_renting`)

Clean-room Odoo 20.0 AGPL-3 Rental application for Complete.

## Features

- Product periodicity settings (`Hours`, `Days`, `Nights`, `Weeks`), default pickup/return clock hours, formatted unit pricing, rental combo consistency validation, and an **In Rental** smart button.
- Interval-aware pricelist multiplication across overlapping validity periods with ceiling period counting and no double-counting at rule boundaries.
- Sales Order rental period range picker, working-calendar default dates, status pills (`Booked`, `Late Pickup`, `Picked-up`, `Late Return`, `Returned`), and modal **Validate a pickup** / **Validate a return** handover wizards with formatted chatter notes.
- Sticky six-card interactive KPI dashboard (`Today`, `Pickups`, `Returns`, `Late`, `To Confirm`, `To Invoice`) above Rental Orders List and Kanban views.
- **Scheduled Rentals** Gantt view grouped by Product with empty-product row expansion, status pill colors and corner ribbons, popover summary, and drag/resize rescheduling with automatic price recomputation.
- Daily-prorated **Rental Analysis** Graph/Pivot SQL report, **Pickup and Return Receipt** PDF report, extended Sales Order PDF metadata, customer portal pickup/return dates, and **Settings -> Rental**.

## License

`AGPL-3.0-only`
