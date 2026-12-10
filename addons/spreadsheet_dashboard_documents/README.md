# Spreadsheet Documents (`spreadsheet_dashboard_documents`)

Auto-installed bridge linking **Documents Spreadsheet** (`documents_spreadsheet`) and **Spreadsheet Dashboard Edition** (`spreadsheet_dashboard_edition`).

## Capabilities

- Exposes **File -> Add to Dashboard** inside active, non-frozen collaborative Documents spreadsheets for internal users authorized to create `spreadsheet.dashboard` records.
- Launches the **Name your dashboard and select its section** wizard (`spreadsheet.document.to.dashboard`) with a trash warning notice, prefilled dashboard name, target dashboard section picker, and access group assignment; creating the dashboard transfers existing cell discussion threads from the Document to the new Dashboard, strips embedded comments, archives the source spreadsheet to Trash, and navigates directly to the created Dashboard.

## Screenshots

![Add to Dashboard wizard modal](../../docs/assets/spreadsheet_dashboard_documents/15-add-to-dashboard-wizard.png)

![Dashboards view focused on the newly promoted dashboard](../../docs/assets/spreadsheet_dashboard_documents/16-dashboard-created-view.png)

![Dark mode Add to Dashboard wizard modal](../../docs/assets/spreadsheet_dashboard_documents/19-add-to-dashboard-wizard.dark.png)
