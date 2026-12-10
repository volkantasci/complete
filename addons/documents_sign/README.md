# Documents - Signatures (`documents_sign`)

Auto-installed bridge linking **Documents** (`documents`) and **Sign** (`sign`).

## Capabilities

- Seeds and protects the shared cross-company **Sign** root folder (blocking deletion, archival, and company restriction), adds a **Go to Sign Document Templates** shortcut inside **Settings -> Documents**, and pins the **Sign** server action across Admin, Internal, Inbox, Sign, Legal, and Finance folders.
- Creates a `sign.template` preserving the source folder and tags directly from selected PDF documents (rejecting non-PDF files, folders, and shortcuts with `UserError`), adds **Documents folder** and **Documents tags** fields onto Sign Template forms, allows attaching existing Documents inside Sign Send Request, and registers an **Import from Documents** entry inside the Sign Templates / Requests cog menu launching a PDF-filtered import modal.
- Archives completed signed PDFs and Certificates of Completion back into the template's folder without creating duplicates during email delivery, grants signer and requester `view` access without downgrading existing `edit` rights, links `sign.request.reference_doc` back to `/odoo/documents/<token>`, and shields Sign-linked records from trash auto-purge garbage collection.

## Screenshots

![Sign Template form showing Documents folder and Documents tags fields](../../docs/assets/documents_sign/18-documents-sign-template-form.png)

![Sign Import from Documents centered modal triggered from the cog menu](../../docs/assets/documents_sign/19-documents-sign-import-wizard.png)
