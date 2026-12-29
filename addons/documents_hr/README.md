# Documents - HR (`documents_hr`)

Auto-installed bridge linking **Documents** (`documents`) and **Employees** (`hr`), including Odoo 20 employee version/contract synchronization.

## Capabilities

- Provisions a per-company **Employees - &lt;Company&gt;** root folder, an `HR (&lt;Company&gt;)` functional access group, private per-employee subfolders (`access_internal="none"`, `access_via_link="none"`), and customizable comma-separated subfolders (preserving non-empty and reserved subfolders on updates).
- Centralizes employee attachments and `hr.version` (contract) documents tagged with `Contracts (HR)` while enforcing strict privacy isolation from non-HR users.
- Places the aggregated **Documents** smart button first in the Employee form button box, opening the employee's private folder with the `No shortcuts` facet active, and computes the employee document count only from folders reachable through the user's accessible folder tree with read permission on the employee folder field.

## Screenshots

![Documents Settings Files Centralization HR employee folder, access group, and subfolders](../../docs/assets/documents_hr/04-documents-settings-centralization-bottom.png)

![Employee form with aggregated Documents smart button placed first in the button box](../../docs/assets/documents_hr/12-documents-hr-employee-form.png)

![Employee private Documents folder opened with No shortcuts filter and subfolders](../../docs/assets/documents_hr/13-documents-hr-employees-folder.png)

![Mobile Employee form stat-buttons bottom sheet displaying Documents count](../../docs/assets/documents_hr/25-documents-employee-form.mobile.png)
