# Helpdesk Mail Plugin

Auto-installed bridge pairing `helpdesk` with `mail_plugin`. Extends the mail
add-in JSON-RPC controller with ticket search, partner recent-ticket payloads,
model/translation whitelists, and an endpoint that creates a Helpdesk ticket
with attachments from an email. Attachments without a usable filename are
created with the fallback name `attachment`; named attachments keep their name.

## License

`AGPL-3.0-only`
