# Worksheet for Maintenance (`maintenance_worksheet`)

Clean-room Odoo 20.0 AGPL-3 module adding property-based worksheet templates, a dedicated **Worksheet** tab on Maintenance Requests, and a bound PDF **Worksheet Report** (`maintenance_worksheet.maintenance_worksheet`).

## Features

- Adds **Maintenance -> Configuration -> Worksheet Templates** for Equipment Managers.
- Adds `worksheet_template_id` and `worksheet_properties` to `maintenance.request`, showing the **Worksheet** tab first whenever a template is selected.
- Provides `maintenance_worksheet.maintenance_request_report` backed by `report.maintenance_worksheet.maintenance_worksheet` reusing `worksheet.worksheet_template_properties_display`. The report checks read access on the current user before rendering (raising the standard access error for users such as portal users), then continues with elevated access for related worksheet data.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile touch) under `docs/assets/maintenance_worksheet/`:

- **Worksheet Templates & Maintenance Request Tab**

  ![Maintenance Worksheet Templates List](../../docs/assets/maintenance_worksheet/maintenance-worksheet-templates-list.png)

  ![Maintenance Request Worksheet Form (Light)](../../docs/assets/maintenance_worksheet/maintenance-request-worksheet-form.png)

  ![Maintenance Request Worksheet Form (Dark)](../../docs/assets/maintenance_worksheet/maintenance-request-worksheet-form-dark.png)

  ![Maintenance Request Worksheet Form (Mobile)](../../docs/assets/maintenance_worksheet/maintenance-request-worksheet-form.mobile.png)

- **Worksheet Report**

  ![Maintenance Worksheet Report (HTML)](../../docs/assets/maintenance_worksheet/maintenance-worksheet-report-html.png)

## License

`AGPL-3.0-only`
