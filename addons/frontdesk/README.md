# Frontdesk (Complete Clean-Room Edition)

Reception desk station configuration, visitor check-in tracking across seven views
(List, Form, Kanban, Graph, Pivot, Calendar, Gantt), printable PDF visitor badges,
automatic checkout, host Discuss/Email notifications with leave checks, and a standalone
public kiosk and mobile QR self check-in application supporting light and dark themes.

License: AGPL-3.0-only.

## Behaviour notes

- The station settings label the visitor-company option **Visitor Company** in the
  model and **Company** on the form; **Notify by Email** keeps its own field label.
  The **Responsibles** help text explains that those users receive a Discuss notice for
  every check-in at the station, whether or not a host is chosen.
- The kiosk privacy-notice panel renders the **Privacy Notice Details** text with
  whitespace preserved (pre-wrap), so line and paragraph breaks typed by an
  administrator stay visible; the details text remains plain text.
- The built-in demo station ships three hosts (Anita Oliver, Jeffrey Kelly, Marc Demo),
  a one-hour automatic-checkout delay, a short privacy notice and a multi-paragraph
  privacy-notice details text.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/frontdesk/`:

![Stations Kanban](../../docs/assets/frontdesk/01-stations-kanban.png)

![Visitors List (Dark)](../../docs/assets/frontdesk/02-visitors-list-dark.png)

![Visitors List (Mobile)](../../docs/assets/frontdesk/02-visitors-list.mobile.png)

![Visitors List](../../docs/assets/frontdesk/02-visitors-list.png)

![Kiosk Welcome (Dark)](../../docs/assets/frontdesk/03-kiosk-welcome-dark.png)

![Kiosk Welcome (Mobile)](../../docs/assets/frontdesk/03-kiosk-welcome.mobile.png)

![Kiosk Welcome](../../docs/assets/frontdesk/03-kiosk-welcome.png)

![Kiosk Host Selection](../../docs/assets/frontdesk/04-kiosk-host-selection.png)
