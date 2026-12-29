# WhatsApp Messaging (Complete Clean-Room Edition)

WhatsApp Business account configuration (supporting both direct Meta Cloud Graph API v23.0
and built-in local Sandbox mode with zero external API keys), message template authoring with
positional and named variables, interactive templates, live WhatsApp chat bubble previews,
single and batch record composers, HMAC-SHA256 webhook verification, blocklist/opt-out
management, Server Actions, and Discuss & Chatter integration.

License: AGPL-3.0-only.

## Behaviour notes

- A template's display name is its name, followed by the account name in square
  brackets when the account has a name (for example `Name [Account]`), then
  `(Archived)` when inactive or `(Draft)` when its status is not approved. An
  unnamed template has an empty display name. Copying an unnamed template without a
  name gives it the translated name `Unnamed (copy)`.
- The Discuss thread banner for blocked contacts and expired 24-hour windows is a
  single-line, non-shrinking flex box with a full warning border, bold text and the
  `rounded-4` class outside a chat window; its inner warning alert spans the remaining
  width without a left rounded corner or left border.
- The messaging menu's all-conversations channel-type filter gains a **WhatsApp**
  entry (WhatsApp icon) when the WhatsApp tab exists; toggling it hides or shows
  WhatsApp channels through the base filter machinery.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/whatsapp/`:

![Templates List](../../docs/assets/whatsapp/01-templates-list.png)

![Template Form](../../docs/assets/whatsapp/02-template-form.png)

![Template Preview](../../docs/assets/whatsapp/03-template-preview.png)

![Composer Wizard (Dark)](../../docs/assets/whatsapp/04-composer-wizard-dark.png)

![Composer Wizard](../../docs/assets/whatsapp/04-composer-wizard.png)

![Discuss Channel (Dark)](../../docs/assets/whatsapp/05-discuss-channel-dark.png)

![Discuss Channel (Mobile)](../../docs/assets/whatsapp/05-discuss-channel.mobile.png)

![Discuss Channel](../../docs/assets/whatsapp/05-discuss-channel.png)
