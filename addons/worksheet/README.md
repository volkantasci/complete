# Worksheets (`worksheet`)

Clean-room Odoo 20.0 AGPL-3 reusable property-based worksheet template framework built natively on `fields.PropertiesDefinition` and `fields.Properties` (no Studio dependency).

## Features

- `worksheet.template` with ordered property definitions, optional multi-company restriction checks against host consumer models, host model validation, computed currency, and usage counting.
- Always-editable `worksheet_properties_definition` OWL widget showing each field's type icon and label, with dark-theme icon adaptation.
- `worksheet_properties` OWL widget exposing an inline desktop **Add Property** prompt and a mobile layout hint when a template has zero properties.
- `worksheet_template_form`, `worksheet_template_list`, and `worksheet_template_kanban` controllers warning users before deleting templates with active worksheets.
- Shared `worksheet.worksheet_template_properties_display` QWeb template and `worksheet_portal.scss` report styles.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile touch) under `docs/assets/worksheet/`:

- **Worksheet Templates Views (List, Kanban & Mobile)**

  ![Worksheet Templates List](../../docs/assets/worksheet/worksheet-templates-list.png)

  ![Worksheet Templates Kanban](../../docs/assets/worksheet/worksheet-templates-kanban.png)

  ![Worksheet Templates Kanban (Mobile)](../../docs/assets/worksheet/worksheet-templates-kanban.mobile.png)

- **Worksheet Template Builder (Light, Dark & Mobile)**

  ![Worksheet Template Form (Light)](../../docs/assets/worksheet/worksheet-template-form.png)

  ![Worksheet Template Form (Dark)](../../docs/assets/worksheet/worksheet-template-form-dark.png)

  ![Worksheet Template Form (Mobile)](../../docs/assets/worksheet/worksheet-template-form.mobile.png)

## License

`AGPL-3.0-only`
