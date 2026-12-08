# Helpdesk

Clean-room AGPL-3 Customer Support & Helpdesk application for Odoo 20 Community.

## Capabilities

- **Helpdesk Overview Dashboard:** Two-panel Personal KPI Banner (`My Tickets` & `My Performance` with inline click-to-edit daily targets and empty-DB sample mode) paired with per-team summary cards and color picker.
- **Multi-View Ticket Management:** Kanban (with stage progress bars, rotting indicators, inline quick create, and safe stage deletion), List (with mixed-team multi-edit stage guard), Activity, Pivot, Graph, Cohort, and Form views with Chatter, `::` Canned Responses, dynamic team-scoped Properties, and working-hours stage duration statusbar.
- **Working-Hours SLA Engine:** Flexible ticket-domain criteria builder, target stage progression, excluded-stage pause/freeze calculation, live policy synchronization, and closure SLA summary notes.
- **Automatic Assignment:** Equal-count rotation, balanced open-ticket workload, and tag-based dispatch honoring 7-day member working calendars and leaves.
- **Customer Ratings, Email Gateway & Portal:** Inbound email alias creation with signature stripping, customer-to-agent exchange response metrics, per-stage rating requests, daily inactivity auto-close + reminder cron, Digest KPI & tips, Tickets/SLA SQL analysis reports with drill-down, and Customer Portal (`/my/tickets`, `/my/ticket/<id>`) with self-service ticket closure.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/helpdesk/`:

![Team Overview (Dark)](../../docs/assets/helpdesk/01-team-overview-dark.png)

![Team Overview (Mobile)](../../docs/assets/helpdesk/01-team-overview.mobile.png)

![Team Overview](../../docs/assets/helpdesk/01-team-overview.png)

![Tickets Kanban](../../docs/assets/helpdesk/02-tickets-kanban.png)

![Ticket Form (Dark)](../../docs/assets/helpdesk/03-ticket-form-dark.png)

![Ticket Form](../../docs/assets/helpdesk/03-ticket-form.png)

![Canned Responses](../../docs/assets/helpdesk/04-canned-responses.png)

![Portal Ticket](../../docs/assets/helpdesk/05-portal-ticket.png)
