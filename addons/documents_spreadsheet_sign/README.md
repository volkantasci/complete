# Spreadsheet Sign (`documents_spreadsheet_sign`)

Auto-installed bridge linking **Documents Spreadsheet** (`documents_spreadsheet`) and **Sign** (`sign`).

## Capabilities

- Exports completed signature request responses from either the **Sign -> All Documents** list toolbar (**Export Answers**) or the Sign Template editor cog menu (**Export Answers**, visible once at least one signed request exists) into a multi-sheet collaborative spreadsheet stored under **Sign -> Sign Request Answers** (reusing and restoring the tracked folder via system parameter).
- Generates frozen bold headers ordered by newest signing date first, boolean checkboxes (`isBoolean`), resolved selection labels, and grouped or per-page initials while rejecting mixed-template selections and unsigned-only exports with clear validation messages.

## Screenshots

![Sign Requests list toolbar showing Export Answers action](../../docs/assets/documents_spreadsheet_sign/11-sign-requests-export-answers.png)

![Sign Template editor cog menu showing Export Answers item](../../docs/assets/documents_spreadsheet_sign/12-sign-template-export-answers.png)
