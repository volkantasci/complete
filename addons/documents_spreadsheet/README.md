# Documents Spreadsheet (`documents_spreadsheet`)

Auto-installed bridge linking **Documents** (`documents`), **Spreadsheet Edition** (`spreadsheet_edition`), and **Base Import** (`base_import`) (`auto_install: ["documents"]`).

## Capabilities

- Stores live collaborative spreadsheets (`handler="spreadsheet"`, `application/o-spreadsheet`) and immutable frozen snapshots (`handler="frozen_spreadsheet"`) directly inside Documents, with workspace filtering (`Spreadsheets`), **New -> Spreadsheet** creation (`Alt+X`), template gallery instantiation with locale synchronization (`UPDATE_LOCALE`), and contributor recency ranking in **Insert in Spreadsheet** (prioritized ahead of Dashboards and accounting working-file sheets).
- Provides reusable `spreadsheet.template` definitions via **File -> Save as template** (stripping comments, assigning default internal access, storing the thumbnail on the creator's display thumbnail only, and cleaning transient context keys on creation), inline-editable template administration with `.osheet.json` downloads, and separate creator (`My Spreadsheet Templates`) versus Documents Manager menu/CRUD access control.
- Converts multi-sheet `.xlsx` workbooks (preserving embedded images, `.rels` root relationship link references, and security guards against invalid, corrupt, or oversized archives) and delimited `.csv` files (via the interactive **File preview** separator and trash-source modal) into collaborative spreadsheets, supports `.osheet.json` uploads with JSON validation, and exports chatter/editor attachments to `.xlsx`.
- Implements **Freeze and Share** to archive a read-only dated snapshot inside a sibling **Frozen spreadsheets** folder (`none`/`none`, no owner) with stored `.xlsx` export, viewer-only access constraints (enforced in ORM, SQL check constraints, and the inline share dialog guard), blocked collaborative dispatches, content downloads serving `.xlsx` (blocking raw live streams), and exclusion from parent-folder access cascades.
- Handles trashed spreadsheets as read-only with a **File is in trash** countdown banner and **Take out of trash** recovery, supports shareable token-based routing (`/odoo/spreadsheet/<token>` redirecting internal users via `307` while preserving the token in the browser URL, and redirecting external users to `/documents/<token>`), exposes resized cached display thumbnails (`/documents/display_thumbnail/<token>`), and guards live Odoo data formulas when spreadsheets are shared externally.

## Screenshots

![Documents New dropdown showing Spreadsheet option](../../docs/assets/documents_spreadsheet/01-documents-new-spreadsheet-dropdown.png)

![Spreadsheets filter active with Freeze and Share toolbar action](../../docs/assets/documents_spreadsheet/02-documents-spreadsheets-filter-freeze.png)

![Create a Spreadsheet or select a Template gallery modal](../../docs/assets/documents_spreadsheet/03-new-spreadsheet-template-gallery.png)

![Collaborative spreadsheet editor with open File menu](../../docs/assets/documents_spreadsheet/04-spreadsheet-editor-file-menu.png)

![Save as template wizard dialog](../../docs/assets/documents_spreadsheet/05-save-as-template-wizard.png)

![Spreadsheet Templates management list with .osheet.json links](../../docs/assets/documents_spreadsheet/06-spreadsheet-templates-list.png)

![CSV File preview and import dialog](../../docs/assets/documents_spreadsheet/07-xlsx-csv-import-modal.png)

![Frozen spreadsheet Share dialog with viewer-only defaults](../../docs/assets/documents_spreadsheet/08-frozen-spreadsheet-share-dialog.png)

![Trashed spreadsheet opened read-only with File is in trash banner](../../docs/assets/documents_spreadsheet/09-trashed-spreadsheet-banner.png)

![Insert in Spreadsheet selector modal placing Spreadsheets tab first](../../docs/assets/documents_spreadsheet/10-insert-in-spreadsheet-modal.png)

![Dark mode New Spreadsheet template gallery modal](../../docs/assets/documents_spreadsheet/17-new-spreadsheet-template-gallery.dark.png)

![Dark mode collaborative spreadsheet editor](../../docs/assets/documents_spreadsheet/18-spreadsheet-editor.dark.png)

![Mobile Documents workspace view](../../docs/assets/documents_spreadsheet/20-documents-workspace-spreadsheets.mobile.png)

![Mobile New Spreadsheet template gallery](../../docs/assets/documents_spreadsheet/21-new-spreadsheet-template-gallery.mobile.png)

![Mobile collaborative spreadsheet editor](../../docs/assets/documents_spreadsheet/22-spreadsheet-editor.mobile.png)
