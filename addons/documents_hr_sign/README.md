# Documents - Contract - Signature (`documents_hr_sign`)

Auto-installed bridge (`auto_install: True`) linking **Documents - HR** (`documents_hr`), **Contract - Signature** (`hr_sign`), and **Documents - Sign** (`documents_sign`).

- **Dependencies:** `documents_hr`, `hr_sign`, `documents_sign`
- **Post-init hook:** `_embed_sign_post_init`
- **License:** AGPL-3

## Capabilities

- Pins the direct Sign template creation server action onto every active company's Employees Documents root folder both at install time and when new company Employees folders are generated.
- Seeds the protected `Signature Request` tag (`document_tag_signature_request`) and blocks manual deletion via `UserError`.
- Routes completed employee and contract-version signature PDFs straight into the employee's private HR folder tagged `Signature Request` (with internal access set to `none`, view-only link access, and no inherited share rows) without creating duplicate records in the generic Sign root folder.

## Screenshots

![Employee private Documents folder showing archived signed PDF tagged Signature Request](../../docs/assets/documents_hr_sign/12-documents-hr-sign-employee-folder.png)
