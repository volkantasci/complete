# Marketing Automation (`marketing_automation`)

Clean-room AGPL-3 implementation of automated multi-step marketing campaigns for
Odoo 20 Community, built on top of `mass_mailing` and `resource`.

## Capabilities

- **Horizontal Flow Editor:** Pan-and-zoom dotted-grid canvas with draggable
  nodes, cubic Bezier SVG connectors, circular `+` edge insertion buttons,
  three-category step palette (**Communicate**, **Flow Rules**, **Actions**),
  **Global Reply Path**, parallel **New Path** forks, zoom toolbar, **Tidy Up**
  auto-layout, and a collapsible right-hand Chatter panel.
- **Six Enrollment Modes:** Filter (with Dynamic Lists), Event (Mailing List
  subscription), Date, Anniversary, Manual, and administrator-managed stateless
  JSON Webhook endpoints (`/mkauto/webhook/<id>/<uuid>` and `/test` dry run).
- **Participant Trace Runner:** Isolated **Launch a Test** wizard and color-coded
  **Participant Trace Flow** view with inline **Run** / **Cancel** actions and
  trace detail dialogs.
- **Cross-App Enrollment & Analytics:** List view **Send to Campaign**, Form cog
  menu **Marketing** submenu (**Add to Campaign** / **See Participants**),
  Templates library, Link Tracker, Traces, and Participants reporting views.
