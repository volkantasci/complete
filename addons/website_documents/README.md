# Documents Website (`website_documents`)

Auto-installed bridge linking **Documents** and **Website**.

## Capabilities

- Adds a stored, writable company-scoped `website_id` field to `documents.document` that automatically resolves to the document company's default website and recalculates recursively when a folder's company changes.
- Uses the assigned website's configured domain when deriving document share URLs (`get_base_url()` and `access_url`).
- Blocks non-superuser assignment of a website belonging to an unrelated, inaccessible company with an `AccessError`.
- Exposes an optional inline-editable **Website** column in the multi-website Documents list view for internal users.
- Escapes `/my/documents` routes to the top browser window inside the Website preview iframe.

## Screenshots

![Documents list view with optional inline-editable Website column](../../docs/assets/website_documents/15-documents-website-list-column.png)
