# Documents - Accounting (`documents_account`)

Auto-installed bridge linking **Documents** (`documents`), **Accounting / Invoicing** (`account`), and **Accounting Reports** (`account_reports`).

## Capabilities

- Provisions and protects the shared **Finance** hierarchy (**Taxes**, **Annual Closing**, and current-year child folder) plus automatic per-journal subfolders (**Sales**, **Purchase**, **Bank**, **Miscellaneous**), matching tags, and editable `documents.account.folder.setting` mappings accessible from **Settings -> Documents -> Journals**.
- Pins six accounting server actions (**Customer Invoice**, **Customer Credit Note**, **Vendor Bill**, **Vendor Refund**, **Import Statement**, **Misc Entry**) supporting single-document form redirects, batch list redirects, company-scoped journal validation, and strict server-action integrity checks.
- Keeps journal entry attachments synchronized bidirectionally (partner, journal folder, tags, and main attachment updates, including keeping the attachment name in sync with the document name on move creation), displays the **Documents** smart button on `account.move` entries with linked files, and guards journal synchronization folders against non-manager edits or deletion. Copying a document or journal only keeps translations for installed languages.
- Detects embedded base64 PDFs inside UBL XML invoices, streams the extracted PDF inline on `/documents/content/<token>` (disabling PDF splitting), and preserves the original raw XML on `?download=1`; extraction is centralized so it also works for documents the caller cannot read directly.
- Adds **Copy to Documents** inside Accounting Reports (e.g., Profit and Loss) launching a centered export wizard to archive selected formats (`PDF`, `XLSX`) directly into **Finance** with chosen tags.

## Screenshots

![Documents workspace root folder hierarchy](../../docs/assets/documents_account/01-documents-workspace-folders.png)

![Finance folder with expanded journal subfolders and accounting actions dropdown](../../docs/assets/documents_account/02-documents-finance-actions.png)

![Documents Settings showing Trash Management and Files Centralization top section](../../docs/assets/documents_account/03-documents-settings-centralization-top.png)

![Editable Journals to synchronize mapping list](../../docs/assets/documents_account/05-documents-account-journal-settings.png)

![Posted Vendor Bill form with Documents smart button and live PDF split preview](../../docs/assets/documents_account/06-documents-account-move-smart-button.png)

![Profit and Loss Copy to Documents export modal](../../docs/assets/documents_account/07-documents-account-report-export-wizard.png)

![Dark mode Finance workspace with selected PDF card and inspector](../../docs/assets/documents_account/21-documents-finance-actions.dark.png)

![Dark mode Documents Settings Files Centralization screen](../../docs/assets/documents_account/22-documents-settings-centralization.dark.png)

![Mobile Documents workspace header and stacked cards](../../docs/assets/documents_account/24-documents-workspace.mobile.png)

![Mobile Documents expanded folder drawer](../../docs/assets/documents_account/26-documents-folders-sheet.mobile.png)
