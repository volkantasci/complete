# eCommerce Rental Planning (`website_sale_renting_planning`)

Clean-room Odoo 20.0 AGPL-3 auto-install bridge linking online rental orders to Planning shifts.

- **Dependencies:** `website_sale_renting`, `planning`
- **Auto-Install:** Yes (`['website_sale_renting', 'planning']`, `application: False`)

## What it adds

- **Rental shifts link:** `planning.slot.rental_order_id` links a Planning shift to the online rental order it prepares (read-only on the shift form).
- **Smart button:** **Rental Shifts** on rental sale orders opens the Planning gantt/calendar/list filtered on the order and shows the linked-shift count.
- **Create Rental Shift:** creates one Planning shift for the order's rental period (start/end = rental dates, allocated hours = rental duration in hours) and opens it; non-rental orders are rejected.

## Notes

- Public Odoo 20 docs describe Rental periods and Planning shifts; the public Enterprise module name is not documented in detail. This bridge implements the documented, testable integration (order -> shift link, smart button, one-click shift creation) and does not claim automatic resource assignment or availability rules.
- No hooks; xpath on `sale.view_order_form` and `planning.complete_planning_slot_form`.
- `tr.po` translations are deferred (NOT DONE in this pass).
