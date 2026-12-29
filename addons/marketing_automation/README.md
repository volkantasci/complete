# Marketing Automation (`marketing_automation`)

Clean-room AGPL-3 implementation of automated multi-step marketing campaigns for
Odoo 20 Community, built on top of `mass_mailing` and `resource`.

## Capabilities

- **Re-enrollment & Synchronization:** A completed or rejected participant blocks manual
  enrollment unless the campaign allows re-enrollment and is not a Filter campaign
  (Filter campaigns ignore the re-enroll flag); a running participant is never duplicated.
  The participant-sync cron selects never-synchronized campaigns and campaigns written
  more than `marketing_automation.cron_sync_delay_hours` hours ago (default 6), processes
  the oldest-written first, writes the failure timestamp before syncing and clears it on
  success. The activities cron writes the execution-failure timestamp back only when it
  was set.
- **Anniversary Matching:** Anniversary campaigns match the record month/day against the
  delay-shifted reference date (29 February matches 1 March in non-leap years and only
  29 February in leap years), and the existing-participant year filter uses the
  anniversary year as a UTC range stored on the participant.
- **Step Dialogs:** Create Step opens with the expand-to-full-screen toggle disabled; the
  activity step forms open at medium dialog size from their own form arch (delay, log
  note, server action, subscribe, trigger) and the Update server-action form opens at
  large size with the flexible update-path field.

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

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile
touch) under `docs/assets/marketing_automation/`:

- **Campaigns Kanban (Draft / Running / Stopped)**

  ![Campaigns Kanban](../../docs/assets/marketing_automation/01-campaigns-kanban.png)

- **New Campaign Onboarding & Built-in Template Picker**

  ![Campaign Onboarding](../../docs/assets/marketing_automation/02-campaign-onboarding.png)

  ![Campaign Template Picker](../../docs/assets/marketing_automation/03-campaign-template-picker.png)

- **Horizontal Flow Editor (Light, Dark & Mobile)**

  ![Running Campaign Flow (Light)](../../docs/assets/marketing_automation/04-campaign-flow-running.png)

  ![Running Campaign Flow (Dark)](../../docs/assets/marketing_automation/04-campaign-flow-running-dark.png)

  ![Running Campaign Flow (Mobile)](../../docs/assets/marketing_automation/04-campaign-flow-running.mobile.png)

- **Three-Category Add Step Menu (10 Actions, Auto-Flipping Popover)**

  ![Add Step Menu](../../docs/assets/marketing_automation/05-add-step-menu.png)

- **Streamlined Step Modals (Send Email Light/Dark & Compact Delay)**

  ![Send Email Step Modal (Light)](../../docs/assets/marketing_automation/06-step-modal-email.png)

  ![Send Email Step Modal (Dark)](../../docs/assets/marketing_automation/06-step-modal-email-dark.png)

  ![Delay Step Modal](../../docs/assets/marketing_automation/07-step-modal-delay.png)

- **Participant Trace Flow (Live Test Execution)**

  ![Participant Trace Flow](../../docs/assets/marketing_automation/08-participant-trace-flow.png)
