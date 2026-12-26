# Product Lifecycle Management (`mrp_plm`)

Clean-room AGPL-3 implementation of Product Lifecycle Management (PLM) for Odoo
20 Community, built on top of `mrp` (`application: True`, sequence `155`).

## Capabilities

- **ECO Pipeline & Types:** Overview dashboard cards with live counts
  (`Engineering Changes`, `My Validations`, `All Validations`, `To Apply`),
  email alias intake (`mail.alias.mixin`), sequential `ECO####: Title` naming,
  Kanban (with cover images, color stripes, and overdue effective dates), List
  (with bulk **Apply Changes**), Calendar, Pivot, Graph, Activity, and Form views.
- **Draft BoM Revisions & Diff Tracking:** One-click **Start Revision** clones
  the active Bill of Materials into an inactive draft revision linked via
  `previous_bom_id`, plus template and variant `product.document` files with
  `origin_attachment_id` tracking. Computes FIFO component, by-product, and
  routing operation deltas (`add` / `update` / `remove`), signed quantities and
  durations, multi-line descriptions, UoM-converted cost deltas, and snapshots
  frozen cost impacts on apply.
- **Multi-Role Stage Approvals & Guards:** Per-stage approval templates
  (`mandatory`, `optional`, `comment`) with duplicate-reviewer validation,
  automatic To-Do activities, Chatter comment-only auto-recording, Approve /
  Reject actions, Kanban state computation (`normal` / `done` / `blocked`), and
  forward-transition / intermediate-blocking-stage guards.
- **Live Rebase & Conflict Resolution:** Non-PLM updates to active baseline BoM
  lines automatically record `bom_rebase_ids` and move sibling ECOs to `rebase`;
  concurrent ECO activation computes `previous_change_ids`. **Apply Rebase**
  merges non-conflicting updates cleanly and flags collisions for **Conflict
  Resolved** override.
- **Cascading Version Updates & Document Sync:** **Update Versions** modal
  wizard with four independent scopes (Product, BoM, Used-In Parent Products,
  Used-In Parent BoMs) discovered via BFS across active BoM lines, posting
  clickable HTML Chatter audit logs and syncing uploaded, renamed, and archived
  ECO documents back to the product template.
- **Cross-App MRP Integration & Reporting:** **ECO Changes Summary** HTML review
  report (`qweb-html`), **Compare BoMs** pivot, **BoM Overview** extension with
  `BoM Version` and clickable `ECOs` drilldown column, cross-product BoM reuse
  with bidirectional version graph, Manufacturing Order **Create ECO** (with
  ratio-scaled draft BoM lines) and outdated BoM **Update BoM**, plus RBAC and
  multi-company isolation.

## Wave R1 (046) deltas

- **Routing-change operation cost:** for an in-progress ECO, an added operation's
  routing line costs the new operation's cost, a removed operation costs the
  negative removed operation's cost, an updated line with a previous operation
  costs the difference between new and previous operation costs, and any other
  line (unchanged or without a previous operation) computes zero. A done ECO line
  keeps its stored frozen cost; the ECO total stays the sum of component and
  routing change costs.
- **BoM Overview ECO columns:** the interactive BoM Overview (and Manufacturing
  Order overview) converts the server's active-ECO flag to a real boolean before
  showing the **BoM Version** and **ECOs** columns, so a count/list payload no
  longer leaves the columns in an unexpected state. Layout, column positions and
  the PDF version stay unchanged.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile
touch) under `docs/assets/mrp_plm/`:

- **PLM Overview Dashboard (Light, Dark & Mobile)**

  ![PLM Overview (Light)](../../docs/assets/mrp_plm/01-plm-overview.png)

  ![PLM Overview (Dark)](../../docs/assets/mrp_plm/01-plm-overview-dark.png)

  ![PLM Overview (Mobile)](../../docs/assets/mrp_plm/01-plm-overview.mobile.png)

- **Engineering Change Orders Kanban Pipeline**

  ![ECOs Kanban](../../docs/assets/mrp_plm/02-ecos-kanban.png)

- **ECO Form & Multi-Role Approvals**

  ![ECO Form & Approvals](../../docs/assets/mrp_plm/03-eco-form-approvals.png)

- **ECO Changes Summary Review Report (Light & Mobile)**

  ![ECO Review Report (Light)](../../docs/assets/mrp_plm/04-eco-review-report.png)

  ![ECO Review Report (Mobile)](../../docs/assets/mrp_plm/04-eco-review-report.mobile.png)

- **ECO Documents Kanban (Light & Dark)**

  ![ECO Documents Kanban (Light)](../../docs/assets/mrp_plm/05-eco-documents-kanban.png)

  ![ECO Documents Kanban (Dark)](../../docs/assets/mrp_plm/05-eco-documents-kanban-dark.png)

- **Cascading Update Versions Wizard**

  ![Update Versions Wizard](../../docs/assets/mrp_plm/06-update-versions-wizard.png)

- **BoM Overview PLM Columns & Manufacturing Order Integration**

  ![BoM Overview PLM](../../docs/assets/mrp_plm/07-bom-overview-plm.png)

  ![Manufacturing Order PLM Integration](../../docs/assets/mrp_plm/08-mo-plm-integration.png)

- **ECO Stage & Approval Template Configuration**

  ![ECO Stage Configuration](../../docs/assets/mrp_plm/09-config-eco-stage.png)
