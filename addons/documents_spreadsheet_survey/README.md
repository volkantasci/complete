# Spreadsheet Survey (`documents_spreadsheet_survey`)

Auto-installed bridge linking **Documents Spreadsheet** (`documents_spreadsheet`) and **Surveys** (`survey`).

## Capabilities

- Adds **Export** on the survey form header and an **Open in Spreadsheet** POST action (`POST /survey/<survey>/analyze-results`) on the Survey Results Statistics page that provisions (or unarchives and reopens) a linked collaborative workbook inside a private **Survey** Documents folder (`none`/`none`, tracked via system parameter) with `edit` permission for the opening user.
- Evaluates the live `=ODOO.SURVEY(<id>)` dynamic array function via `SurveyPlugin` (`computeArray` backed by batched server RPC with per-survey error isolation), formats results in a banded dynamic filter table (`TableStyleMedium5`) with frozen headers and widened columns, and exposes **See survey** (header row) and **See survey participation** (response rows) cell context-menu actions resolving spilled array origins cleanly.

## Screenshots

![Survey form header showing Export button](../../docs/assets/documents_spreadsheet_survey/13-survey-form-export-button.png)

![Live ODOO.SURVEY dynamic table with cell context menu](../../docs/assets/documents_spreadsheet_survey/14-survey-results-spreadsheet.png)
