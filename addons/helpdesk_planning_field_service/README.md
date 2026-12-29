# Helpdesk Field Service

Auto-installed bridge pairing `helpdesk` with `planning_field_service`. Adds
**Plan Intervention** and **Shifts / Done** actions on tickets, a **Ticket**
smart button on interventions, completion chatter feedback, ticket scheduled
date computation from linked interventions, and portal cross-links between
tickets and intervention reports. The planning slot search view inherits the
field-service slot search view and appends a hidden **Ticket** field
(`helpdesk_ticket_id`) after the slot name so ticket-context slot searches keep
working without a second visible search entry.

## License

`AGPL-3.0-only`
