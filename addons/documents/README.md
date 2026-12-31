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
- Image documents (PNG/JPEG/GIF/WebP/BMP/TIFF) without a stored thumbnail get the same treatment:
  the image is downscaled on a canvas in the browser and persisted through the same endpoint, so
  the card shows the image thumbnail; documents with a stored thumbnail are left untouched, SVG
  keeps the generic file-type tile, and undecodable images fall back to it without breaking the
  workspace.

## Wave R1 delta (batch 043)

- **Duplicate guard:** only internal users see the Duplicate action (workspace selection and
  preview cards). Copying into a folder where the user is not an editor, or to another owner,
  raises an access error; a copy without an explicit destination lands in the user's own drive
  when the source folder is not editable. Copying an unreadable attachment and setting an
  alias without Documents Manager rights are refused.
- **Split PDF owner:** splitting another user's PDF keeps the original owner on the new
  documents while the editor keeps edit permission.
- **Trash protection hierarchy:** the protected-folder domain also keeps the ancestors of
  protected folders (accounting journal sync folders); the trash cleanup and removable
  parent-folder checks use the same hierarchy domain.
- **Bridge folder constraint:** a record folder field (on models using `documents.mixin`) cannot
  be bound to a company bridge folder (employee, project, recruitment, product, fleet,
  approvals or accounting root folders); a validation error is raised.
- **Write guards:** empty writes are no-ops; writing raw content binds its attachment and
  clears a dangling record link; activating a document re-links its attachment; the company
  update runs before request conversions.
- **Folder move chatter:** moving documents posts one "moved in" / "moved out" message per
  tracking author on the source and destination folders.
- **UI affordances:** select-all appears only with records, drag is disabled on mobile and
  in trash/filtered views, moved counts are reported, and URL cards fill the preview area.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/documents/`:

![Documents Kanban (Dark)](../../docs/assets/documents/01-documents-kanban-dark.png)

![Documents Kanban (Mobile)](../../docs/assets/documents/01-documents-kanban.mobile.png)

![Documents Kanban](../../docs/assets/documents/01-documents-kanban.png)

![Documents List](../../docs/assets/documents/02-documents-list.png)

![Document Preview](../../docs/assets/documents/03-document-preview.png)

![Share Modal](../../docs/assets/documents/04-share-modal.png)

![Request Modal](../../docs/assets/documents/05-request-modal.png)
