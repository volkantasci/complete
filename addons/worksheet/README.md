# Worksheets (`worksheet`)

Reusable property-based worksheet template framework for Odoo 20 built natively on `fields.PropertiesDefinition` and `fields.Properties` (no Studio dependency).

## Features
- `worksheet.template` with ordered property definitions, optional multi-company restriction checks against host consumer models, host model validation, computed currency, and usage counting.
- Always-editable `worksheet_properties_definition` OWL widget showing each field's type icon and label.
- `worksheet_properties` OWL widget exposing an inline desktop **Add Property** prompt and a mobile layout hint when a template has zero properties.
- `worksheet_template_form`, `worksheet_template_list`, and `worksheet_template_kanban` controllers warning users before deleting templates with active worksheets.
- Shared `worksheet.worksheet_template_properties_display` QWeb template and `worksheet_portal.scss` report styles.
