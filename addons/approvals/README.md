# Approvals (`approvals`)

Clean-room AGPL-3 implementation of internal approval workflows for Odoo 20 Community.

## Key Capabilities

- **Category Dashboard Kanban (`approvals_category_kanban`):** Displays active approval
  categories with custom illustrations, quick **New Request** launchers, live **To Review**
  counters for officers and approvers, and card management menus with archive confirmation.
- **Dynamic Request Fields & Properties:** Each category governs whether Document, Contact,
  Date, Period, Product lines, Quantity, Amount, Reference, and Location are required,
  optional, or hidden, alongside category-scoped custom properties and optional prefixed
  sequences.
- **Parallel Multi-Approver Engine:** Submits requests to all configured approvers
  simultaneously, optionally injecting the requester's HR manager as a required approver.
  Enforces minimum approval counts, required approver sign-offs, instant refusal precedence,
  decision withdrawal, and officer **Force Approval** overrides.
- **Document Preview & Locks:** Inline **Attach Document** widget uploads files directly to
  requests, populates the side-by-side attachment viewer, and locks attachments against
  deletion or detachment once a request is Approved, Refused, or Canceled.
- **Chatter & Activity Popover Actions:** Replaces standard Mark Done / Edit controls on
  `Approval` activities with inline **Approve** and **Refuse** triggers in both the form
  Chatter and Kanban/List activity popovers.
- **Printable PDF Summary:** QWeb PDF report (`approvals.action_report_approval_request`)
  rendering request metadata, approver checkmarks, dynamic fields, product lines, justification,
  and attached filenames.

## Security Roles

- **Internal User (`base.group_user`):** Creates and manages own Draft/Canceled requests and
  records decisions on assigned approver lines.
- **Officer (`approvals.group_approval_user`):** Views all requests in allowed companies,
  edits Request Owner and Approver lines on Draft requests, and executes **Force Approval**.
- **Administrator (`approvals.group_approval_manager`):** Full category and product setup plus
  full request administration (Approved requests remain protected from deletion and must be
  archived).

## License

`AGPL-3.0-only` — Copyright 2026 Complete contributors.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/approvals/`:

![Approvals Dashboard (Dark)](../../docs/assets/approvals/01-approvals-dashboard-dark.png)

![Approvals Dashboard (Mobile)](../../docs/assets/approvals/01-approvals-dashboard.mobile.png)

![Approvals Dashboard](../../docs/assets/approvals/01-approvals-dashboard.png)

![My Requests Kanban](../../docs/assets/approvals/02-my-requests-kanban.png)

![Request Form Pending (Dark)](../../docs/assets/approvals/03-request-form-pending-dark.png)

![Request Form Pending (Mobile)](../../docs/assets/approvals/03-request-form-pending.mobile.png)

![Request Form Pending](../../docs/assets/approvals/03-request-form-pending.png)

![Category Form](../../docs/assets/approvals/04-category-form.png)
