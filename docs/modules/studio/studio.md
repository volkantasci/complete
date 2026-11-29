# Complete Studio (Phase 9)

Phase 9 delivers a clean-room, declarative No-Code Studio and AI Schema Architect on Odoo 20
Community — enabling teams to build custom applications, extend existing models and views,
deploy native automation rules, and graduate customizations cleanly to Git as installable
Odoo 20 addon ZIP archives.

## Modules Included (`addons/`, AGPL-3.0-only)

1. **`complete_studio`** — Declarative Custom App, View, Field & Automation Studio:
   - **Custom Apps (`complete.studio.app`):** Define live `x_*` Odoo models, custom fields
     (`char`, `text`, `html`, `integer`, `float`, `boolean`, `date`, `datetime`, `selection`,
     `many2one`), chatter/activities support, generated List/Form/Search views, window action,
     top-level menu, and `ir.access` permissions with one-click **`Publish App`** and clean
     **`Unpublish & Rollback`**.
   - **Installable Addon ZIP Exporter (`action_export_addon_zip`):** Generates a ready-to-install
     Odoo 20 Python addon archive (`__manifest__.py`, `models/`, `views/`, `security/ir.access.csv`)
     with AGPL-3.0-only SPDX headers so prototypes can graduate into source control cleanly.
   - **Model & View Extensions (`complete.studio.extension`):** Add custom `x_*` fields and
     validated XPath form/list view inheritances (supporting custom tabs or groups) onto any
     existing Odoo model (`res.partner`, `sale.order`, `project.task`, etc.) with clean **`Revert`**.
   - **Automations (`complete.studio.automation`):** Declarative wrapper deploying native Odoo 20
     `base.automation` rules and `ir.actions.server` handlers (`update_field`, `post_note`,
     `schedule_activity`, or custom Python snippets) with one-click deploy and disable.

2. **`complete_studio_ai`** — Self-hosted AI Schema & Automation Architect via `complete_ai_gateway`:
   - `complete.studio.app`: **`AI Design Schema`** turns a plain Turkish or English business
     description into structured fields ready for 1-click live publication.
   - `complete.studio.extension`: **`AI Suggest Fields`** recommends typed `x_*` fields and
     section layout for any existing Odoo model.
   - `complete.studio.automation`: **`AI Draft Rule`** translates plain-language workflow
     requirements into trigger, domain filter, and action definitions.

## Verification

Both Phase 9 modules are co-installed and verified with `tr_TR` active against Odoo 20 Community,
including dynamic live model creation/CRUD, addon ZIP verification, view inheritance, and live
`base.automation` execution.

Back to the [roadmap](../../roadmap.md).
