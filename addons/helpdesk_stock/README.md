# Helpdesk Stock

Bridge pairing `helpdesk` with `stock` and after-sales returns. Adds the
**Return** wizard and **Replacement** action on tickets, links return and
replacement pickings back to the ticket with smart buttons, chatter
notifications, and privacy guards for private teams.

## Dependencies

`helpdesk_sale`, `stock`.

## Screenshots

- [helpdesk stock return wizard](../../docs/assets/helpdesk_bridges/09-helpdesk-stock-return-wizard.png)
- [helpdesk stock picking form](../../docs/assets/helpdesk_bridges/10-helpdesk-stock-picking-form.png)

## Provenance

Clean-room implementation for slice 039-wave-e5a-helpdesk-bridges from the locked slice specification.

## Demo data

Slice 048 R14 (confirming the integration demo sale orders through the shared
`sale.order._action_confirm_demo` helper) is reference-only on Complete: this
module ships no demo data and its manifest declares no `demo` files, so no
runtime or demo change applies here.
