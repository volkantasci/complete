# Documents (`documents`)

Standalone clean-room Odoo 20.0 Drive-style Documents application for Complete.
Provides unified `documents.document` records (folders, binary files, URLs, and
upload requests), Folders-only SearchPanel with virtual Drive roots, 3-pane
Kanban/List/Activity workspace with right-hand Details + Chatter panel,
non-modal side-by-side Preview Viewer, Share & File Request dialogs, version
history, locking, Trash retention, pinned Server Actions, and public/portal
routes. Coexists cleanly alongside `oca/dms*`.

## GitHub issue #3 follow-up

- Non-Latin (for example Arabic) document names no longer fail the public content endpoint: the
  inline and download responses send an RFC 6266 UTF-8 `Content-Disposition` header instead of
  raw Unicode in a latin-1 header (which returned a 500); the zip download uses the same helper.
- Uploaded PDFs get a real card thumbnail like the seeded sample documents: the first page is
  rendered in the browser with PDF.js and stored through the existing
  `/documents/document/<id>/update_thumbnail` endpoint; failures are best-effort and keep the
  generic file icon.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/documents/`:

![Documents Kanban (Dark)](../../docs/assets/documents/01-documents-kanban-dark.png)

![Documents Kanban (Mobile)](../../docs/assets/documents/01-documents-kanban.mobile.png)

![Documents Kanban](../../docs/assets/documents/01-documents-kanban.png)

![Documents List](../../docs/assets/documents/02-documents-list.png)

![Document Preview](../../docs/assets/documents/03-document-preview.png)

![Share Modal](../../docs/assets/documents/04-share-modal.png)

![Request Modal](../../docs/assets/documents/05-request-modal.png)
