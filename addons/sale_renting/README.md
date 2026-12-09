# Rental (`sale_renting`)

Clean-room Odoo 20.0 AGPL-3 Rental application for Complete, built on top of
`sale` and `web_gantt` (`application: True`, sequence `160`).

## Features

- Product periodicity settings (`Hours`, `Days`, `Nights`, `Weeks`), default pickup/return clock hours, formatted unit pricing, rental combo consistency validation, and an **In Rental** smart button.
- Interval-aware pricelist multiplication across overlapping validity periods with ceiling period counting and no double-counting at rule boundaries.
- Sales Order rental period range picker, working-calendar default dates, status pills (`Booked`, `Late Pickup`, `Picked-up`, `Late Return`, `Returned`), and modal **Validate a pickup** / **Validate a return** handover wizards with formatted chatter notes.
- Sticky six-card interactive KPI dashboard (`Today`, `Pickups`, `Returns`, `Late`, `To Confirm`, `To Invoice`) above Rental Orders List and Kanban views.
- **Scheduled Rentals** Gantt view grouped by Product with empty-product row expansion, status pill colors and corner ribbons, popover summary, and drag/resize rescheduling with automatic price recomputation.
- Daily-prorated **Rental Analysis** Graph/Pivot SQL report, **Pickup and Return Receipt** report, extended Sales Order PDF metadata, customer portal pickup/return dates, and **Settings -> Rental**.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile
touch) under `docs/assets/sale_renting/`:

- **Rental Orders List & KPI Dashboard (Light, Dark & Late Filter)**

  ![Rental Orders List (Light)](../../docs/assets/sale_renting/01-rental-orders-list.png)

  ![Rental Orders List (Dark)](../../docs/assets/sale_renting/01-rental-orders-list-dark.png)

  ![Rental Orders Filtered by Late KPI](../../docs/assets/sale_renting/02-rental-orders-filtered.png)

- **Rental Orders Kanban & Calendar (Desktop & Mobile)**

  ![Rental Orders Kanban (Light)](../../docs/assets/sale_renting/03-rental-orders-kanban.png)

  ![Rental Orders Kanban (Mobile)](../../docs/assets/sale_renting/03-rental-orders-kanban.mobile.png)

  ![Rental Orders Calendar](../../docs/assets/sale_renting/04-rental-orders-calendar.png)

- **Rental Order Form & Overdue Return Wizard**

  ![Rental Order Form (Late Return)](../../docs/assets/sale_renting/05-rental-order-form-late.png)

  ![Validate a Return Wizard](../../docs/assets/sale_renting/06-rental-return-wizard.png)

- **Scheduled Rentals Gantt (Light, Dark & Popover)**

  ![Scheduled Rentals Gantt (Light)](../../docs/assets/sale_renting/07-rental-schedule-gantt.png)

  ![Scheduled Rentals Gantt (Dark)](../../docs/assets/sale_renting/07-rental-schedule-gantt-dark.png)

  ![Scheduled Rentals Gantt Popover](../../docs/assets/sale_renting/08-rental-schedule-popover.png)

- **Rentable Products, Analysis & Pickup Receipt**

  ![Rentable Products Kanban](../../docs/assets/sale_renting/09-rental-products-kanban.png)

  ![Rental Analysis Graph](../../docs/assets/sale_renting/10-rental-report-graph.png)

  ![Pickup Receipt Report](../../docs/assets/sale_renting/11-rental-pickup-receipt.png)

## License

`AGPL-3.0-only`
