Sign
====

Open-source AGPL-3 Sign application for reusable signature templates, multi-role signing workflows, cryptographic SHA-256 document sealing, and immutable audit logs.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/sign/`:

![Sign Requests (Dark)](../../docs/assets/sign/01-sign-requests-dark.png)

![Sign Requests (Mobile)](../../docs/assets/sign/01-sign-requests.mobile.png)

![Sign Requests](../../docs/assets/sign/01-sign-requests.png)

![Sign Templates](../../docs/assets/sign/02-sign-templates.png)

![Sign Template Editor (Dark)](../../docs/assets/sign/03-sign-template-editor-dark.png)

![Sign Template Editor](../../docs/assets/sign/03-sign-template-editor.png)

## Behaviour notes (R1 batch 043 deltas)

- **Queued signer emails:** next-batch signature invitations and completed-document notifications are queued as outgoing mail and the mail queue manager cron (`mail.ir_cron_mail_scheduler_action`) is triggered when it exists; without the cron the mails stay queued and the flow still completes.
- **Pooled long signer values:** values longer than 1024 characters (signature/initials data URIs) are stored once in the signer page value pool and referenced from each item, keeping short values inline; the client restores them before grouping per document.
- **AcroForm preservation:** preparing the signable PDF keeps the source AcroForm form dictionary (including form-level flags such as display-without-appearance) while locking non-signature widgets read-only.
- **Linked record, redirect and fallback:** the linked-record action ignores candidate window actions whose domain or context references the active record id; the Sign User redirect carries `document_count`; the template editor returns to the templates kanban when the template no longer exists.
- **Dialogs and options:** thank-you/refusal dialogs share the exported `thankYouDialogProps` schema, and the refusal dialog is the public signer's post-decline confirmation.
