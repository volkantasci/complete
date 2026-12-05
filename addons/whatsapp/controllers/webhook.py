# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import hashlib
import hmac
import json

from markupsafe import Markup, escape
from odoo import _, http
from odoo.http import Response, request
from odoo.tools import consteq
from werkzeug.exceptions import Forbidden


class WhatsAppWebhookController(http.Controller):
    @http.route(
        ["/whatsapp/webhook/", "/whatsapp/webhook"],
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
    )
    def webhook_verify(self, **kwargs):
        mode = kwargs.get("hub.mode")
        verify_token = kwargs.get("hub.verify_token") or ""
        challenge = kwargs.get("hub.challenge") or ""
        if mode != "subscribe" or not verify_token:
            return Response("Forbidden", status=403)
        accounts = request.env["whatsapp.account"].sudo().search([("active", "=", True)])
        for acc in accounts:
            if acc.webhook_verify_token and consteq(acc.webhook_verify_token, verify_token):
                return Response(challenge, status=200, content_type="text/plain")
        return Response("Forbidden", status=403)

    def _verify_signature(self, raw_body, signature_header, app_secret):
        if not signature_header or not signature_header.startswith("sha256=") or not app_secret:
            return False
        provided = signature_header.split("sha256=", 1)[1].strip()
        expected = hmac.new(
            app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return consteq(expected, provided)

    def _find_account_for_entry(self, entry):
        Account = request.env["whatsapp.account"].sudo()
        account_uid = str(entry.get("id") or "")
        for change in entry.get("changes") or []:
            meta = (change.get("value") or {}).get("metadata") or {}
            phone_uid = str(meta.get("phone_number_id") or "")
            if phone_uid:
                acc = Account.search([("phone_uid", "=", phone_uid)], limit=1)
                if acc:
                    return acc
        if account_uid:
            return Account.search([("account_uid", "=", account_uid)], limit=1)
        return Account.browse()

    def _handle_template_change(self, account, field_name, value):
        Template = request.env["whatsapp.template"].sudo()
        tpl_uid = str(value.get("message_template_id") or "")
        tpl_name = value.get("message_template_name") or ""
        tpl_lang = value.get("message_template_language") or ""
        domain = [("wa_account_id", "=", account.id)]
        if tpl_uid:
            tpl = Template.search(domain + [("wa_template_uid", "=", tpl_uid)], limit=1)
        else:
            tpl = Template.browse()
        if not tpl and tpl_name:
            extra = [("template_name", "=", tpl_name)]
            if tpl_lang:
                extra.append(("lang_code", "=", tpl_lang))
            tpl = Template.search(domain + extra, limit=1)
        if not tpl:
            return

        if field_name == "message_template_status_update":
            event = (value.get("event") or "").lower()
            reason = value.get("reason") or ""
            if event in dict(tpl._fields["status"].selection):
                tpl.write({"status": event, "error_msg": reason or False})
            if event == "rejected" and reason:
                tpl.message_post(
                    body=Markup("<p>%s</p>")
                    % escape(_("Template rejected by WhatsApp: %(reason)s", reason=reason)),
                    message_type="notification",
                    subtype_xmlid="mail.mt_note",
                )
        elif field_name == "message_template_quality_update":
            score = (value.get("new_quality_score") or "none").lower()
            if score in ("none", "red", "yellow", "green"):
                tpl.write({"quality": score})
        elif field_name == "template_category_update":
            cat = (value.get("new_category") or "").lower()
            if cat in ("authentication", "marketing", "utility"):
                tpl.write({"template_type": cat})

    @http.route(
        ["/whatsapp/webhook/", "/whatsapp/webhook"],
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def webhook_receive(self, **kwargs):
        raw_body = request.httprequest.get_data() or b""
        sig_header = request.httprequest.headers.get("X-Hub-Signature-256", "")
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except Exception as exc:
            raise Forbidden("Invalid JSON payload") from exc

        entries = payload.get("entry") or []
        if not entries:
            raise Forbidden("Missing webhook entry")

        for entry in entries:
            account = self._find_account_for_entry(entry)
            if not account or not self._verify_signature(raw_body, sig_header, account.app_secret):
                raise Forbidden("Invalid webhook signature")
            for change in entry.get("changes") or []:
                field_name = change.get("field") or ""
                val = change.get("value") or {}
                if field_name == "messages":
                    if val.get("messages"):
                        account._process_messages(val)
                    if val.get("statuses"):
                        request.env["whatsapp.message"].sudo()._process_statuses(val)
                elif field_name in (
                    "message_template_status_update",
                    "message_template_quality_update",
                    "template_category_update",
                ):
                    self._handle_template_change(account, field_name, val)

        return Response("OK", status=200, content_type="text/plain")
