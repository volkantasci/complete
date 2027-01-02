# Website Sign (`website_sign`)

Auto-installed bridge (`depends: website, sign`) that exposes an electronic-signature
request flow on the public website, reusing Complete's `sign` module end to end.

## What it does

- Adds a **website sign template** registry (`website.sign.template`) where staff choose
  what a visitor may request: either an existing `sign.template` or a PDF stored on the
  entry (`origin = website`), which becomes a one-time sign template for that visitor.
- Installs the public page **`/sign/request`** (website page `website_sign.website_sign_request_page_record`):
  the visitor selects the document, enters full name and email, accepts the e-signature
  terms and submits. Odoo creates a partner, a `sign.request` (no invitation email needed)
  and redirects to the **existing public signer page** `/sign/document/<id>/<token>`.
- Seeds one published entry ("Standard agreement") with a generated sample PDF and a
  signature field on page 1, so the flow works out of the box.
- Exposes the Settings toggle **Website Signature Requests**
  (`ir.config_parameter` key `website_sign.enabled`, default on) under Sign Settings;
  when disabled the page and POST both refuse to create requests.
- Validation errors are rendered on the page (missing name/email, invalid email, terms not
  accepted, no document chosen); no sign request is created on invalid input.

## Interpretation and limits

- The old Enterprise `website_sign` module is not public; this is a clean-room implementation
  of the public documented behaviour "sign documents online" plus a website surface. It does
  not clone any private Enterprise screens or models.
- Only a website *request* surface is added; the signing canvas, audit log and portal
  `/my/signatures` list come unchanged from the `sign` module.
- Email sending of the invitation is suppressed for website requests (`no_sign_mail`): the
  visitor opens the signing page immediately from the confirmation page.
- The seeded entry is created at install time; creating further entries from the backend UI is
  deliberately minimal (model + access rules only, no custom backend menu).
- `i18n/tr.po` is NOT DONE in this time-box.

## License

`AGPL-3.0-only`
