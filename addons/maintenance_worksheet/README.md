# Worksheet for Maintenance (`maintenance_worksheet`)

Adds property-based worksheet templates, a dedicated **Worksheet** tab on Maintenance Requests, and a bound PDF **Worksheet Report** (`maintenance_worksheet.maintenance_worksheet`).

## Features
- Adds **Maintenance -> Configuration -> Worksheet Templates** for Equipment Managers.
- Adds `worksheet_template_id` and `worksheet_properties` to `maintenance.request`, showing the **Worksheet** tab first whenever a template is selected.
- Provides `maintenance_worksheet.maintenance_request_report` backed by `report.maintenance_worksheet.maintenance_worksheet` reusing `worksheet.worksheet_template_properties_display`.
