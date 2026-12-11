# WhatsApp-Sign (`whatsapp_sign`)

Auto-installed bridge (`auto_install: True`) linking **Sign** (`sign`) with **WhatsApp** (`whatsapp`).

- **Dependencies:** `sign`, `whatsapp`
- **License:** AGPL-3

## Capabilities

- Adds a company-scoped **Send Requests through WhatsApp** toggle and template selectors (Request, Completion, Refusal) inside Sign Settings alongside three seeded utility WhatsApp templates bound to `sign.request.item`.
- Displays the primary **Send via WhatsApp** action in the `New Signature Request` wizard when approved templates are configured for the active company, validates recipient phone numbers before dispatch, and safely falls back to email whenever WhatsApp completion or refusal templates are unavailable.
- Serves token-authenticated supporting attachment downloads (`/sign/download/attachments/<request_id>/<token>`, returning a single file or ZIP archive with `404` for invalid tokens) and renders masked `******1234` **Phone Verification\*** details on the Sign Completion Certificate.

## Screenshots

![Sign Settings WhatsApp delivery configuration block](../../docs/assets/whatsapp_sign/10-whatsapp-sign-settings.png)

![New Signature Request modal with Send via WhatsApp button](../../docs/assets/whatsapp_sign/11-whatsapp-sign-send-wizard.png)

![New Signature Request modal with Send via WhatsApp button in dark mode](../../docs/assets/whatsapp_sign/23-whatsapp-sign-send-wizard.dark.png)
