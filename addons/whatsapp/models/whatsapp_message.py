# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import _, api, fields, models

from ..tools.whatsapp_api import WhatsAppApi, WhatsAppError
from ..tools.whatsapp_utils import (
    OPT_OUT_KEYWORDS,
    SUPPORTED_ATTACHMENT_TYPES,
    attachment_wa_category,
    format_wa_phone,
    normalize_opt_out_text,
)

BOUNCED_ERROR_CODES = {131026, 131047, 131051, 131052, 131053}


class WhatsAppMessage(models.Model):
    _name = "whatsapp.message"
    _description = "WhatsApp Message"
    _rec_name = "mobile_number"
    _order = "id desc"

    _SUPPORTED_ATTACHMENT_TYPE = SUPPORTED_ATTACHMENT_TYPES

    _unique_msg_uid = models.Constraint("UNIQUE(msg_uid)", "WhatsApp message UID must be unique.")

    mobile_number = fields.Char(string="Sent to")
    mobile_number_formatted = fields.Char(
        compute="_calc_mobile_formatted",
        readonly=False,
        store=True,
        string="Formatted Phone",
    )
    is_number_blocked = fields.Boolean(
        string="Blocked Number",
        compute="_calc_is_number_blocked",
    )
    message_type = fields.Selection(
        [("outbound", "Outbound"), ("inbound", "Inbound")],
        string="Message Type",
        default="outbound",
        required=True,
    )
    state = fields.Selection(
        [
            ("outgoing", "In Queue"),
            ("sent", "Sent"),
            ("delivered", "Delivered"),
            ("read", "Read"),
            ("replied", "Replied"),
            ("received", "Received"),
            ("error", "Failed"),
            ("bounced", "Bounced"),
            ("cancel", "Cancelled"),
        ],
        string="State",
        default="outgoing",
        required=True,
    )
    failure_type = fields.Selection(
        [
            ("account", "Account Error"),
            ("blacklisted", "Blacklisted / Blocked"),
            ("network", "Network Error"),
            ("outdated_channel", "Expired 24h Window"),
            ("phone_invalid", "Invalid Phone Number"),
            ("template", "Template Error"),
            ("unknown", "Unknown Error"),
            ("whatsapp_recoverable", "Recoverable API Error"),
            ("whatsapp_unrecoverable", "Unrecoverable API Error"),
        ],
        string="Failure Type",
    )
    failure_reason = fields.Char(string="Failure Reason")
    free_text_json = fields.Json(string="Free Text Values")
    wa_template_id = fields.Many2one("whatsapp.template", string="Template")
    wa_interactive_id = fields.Many2one("whatsapp.interactive", string="Interactive")
    msg_uid = fields.Char(string="WhatsApp Message ID", copy=False)
    wa_account_id = fields.Many2one("whatsapp.account", string="WhatsApp Account")
    parent_id = fields.Many2one(
        "whatsapp.message",
        string="Parent Message",
        ondelete="set null",
    )
    mail_message_id = fields.Many2one(
        "mail.message",
        string="Related Mail Message",
        index=True,
        ondelete="set null",
    )
    body = fields.Html(string="Body", related="mail_message_id.body", readonly=True)

    @api.depends("mobile_number")
    def _calc_mobile_formatted(self):
        for msg in self:
            if msg.mobile_number:
                formatted = format_wa_phone(msg.mobile_number, force_format="WHATSAPP")
                msg.mobile_number_formatted = formatted or "".join(
                    ch for ch in msg.mobile_number if ch.isdigit()
                )
            else:
                msg.mobile_number_formatted = False

    def _is_phone_blacklisted_or_blocked(self, raw_number, account):
        e164 = format_wa_phone(raw_number, force_format="E164")
        if not e164:
            return False
        if (
            self.env["phone.blacklist"]
            .sudo()
            .search_count([("number", "=", e164), ("active", "=", True)])
        ):
            return True
        if account and self.env["whatsapp.blocklist"].sudo().search_count(
            [("wa_account_id", "=", account.id), ("number", "=", e164), ("active", "=", True)]
        ):
            return True
        return False

    @api.depends("mobile_number", "wa_account_id")
    def _calc_is_number_blocked(self):
        for msg in self:
            msg.is_number_blocked = msg._is_phone_blacklisted_or_blocked(
                msg.mobile_number, msg.wa_account_id
            )

    def _handle_inbound_opt_out_opt_in(self, body_text):
        self.ensure_one()
        normalized = normalize_opt_out_text(body_text)
        e164 = format_wa_phone(
            self.mobile_number or f"+{self.mobile_number_formatted}", force_format="E164"
        )
        if not e164:
            return
        Blacklist = self.env["phone.blacklist"].sudo()
        if normalized in OPT_OUT_KEYWORDS:
            Blacklist._add([e164], message=_("Automatic opt-out via WhatsApp keyword."))
        elif normalized:
            existing = Blacklist.search([("number", "=", e164), ("active", "=", True)])
            if existing:
                Blacklist._remove([e164], message=_("Automatic opt-in via WhatsApp reply."))

    def button_cancel_send(self):
        self.filtered(lambda m: m.state == "outgoing").write({"state": "cancel"})
        return True

    def button_resend(self):
        return self._resend_failed()

    def _resend_failed(self):
        to_retry = self.filtered(
            lambda m: m.state in ("error", "cancel") and m.failure_type != "whatsapp_unrecoverable"
        )
        valid_retry = self.env["whatsapp.message"]
        for msg in to_retry:
            if (
                not msg.wa_template_id
                and msg.mail_message_id
                and msg.mail_message_id.model == "discuss.channel"
                and msg.mail_message_id.res_id
            ):
                ch = self.env["discuss.channel"].sudo().browse(msg.mail_message_id.res_id).exists()
                if ch and ch.channel_type == "whatsapp" and not ch.whatsapp_channel_active:
                    msg.write(
                        {
                            "state": "cancel",
                            "failure_type": "outdated_channel",
                            "failure_reason": _(
                                "Cannot resend message because the 24-hour customer window expired."
                            ),
                        }
                    )
                    continue
            valid_retry |= msg
        if valid_retry:
            valid_retry.write({"state": "outgoing", "failure_type": False, "failure_reason": False})
            cron = self.env.ref("whatsapp.ir_cron_send_whatsapp_queue", raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger()
        return True

    @api.model
    def _send_cron(self):
        # Prioritize non-template interactive/chat replies ahead of template broadcasts
        chats = self.search(
            [("state", "=", "outgoing"), ("wa_template_id", "=", False)],
            order="id asc",
            limit=500,
        )
        remaining = 500 - len(chats)
        templates = (
            self.search(
                [("state", "=", "outgoing"), ("wa_template_id", "!=", False)],
                order="id asc",
                limit=remaining,
            )
            if remaining > 0
            else self.browse()
        )
        batch = chats | templates
        if batch:
            batch._send_message(with_commit=False)
        if len(batch) >= 500:
            cron = self.env.ref("whatsapp.ir_cron_send_whatsapp_queue", raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger()
        return len(batch)

    def _send(self, force_send_by_cron=False):
        if len(self) > 1 or force_send_by_cron:
            cron = self.env.ref("whatsapp.ir_cron_send_whatsapp_queue", raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger()
            return
        self._send_message(with_commit=False)

    def _prepare_attachment_vals(self, attachment, wa_account_id):
        if not attachment:
            return False, False
        category = attachment_wa_category(attachment.mimetype) or "document"
        api_client = WhatsAppApi(wa_account_id)
        raw_val = attachment.sudo().raw
        raw_bytes = raw_val.read() if hasattr(raw_val, "read") else bytes(raw_val or b"")
        media_id = api_client.upload_media(
            raw_bytes, attachment.mimetype or "application/octet-stream", attachment.name or "file"
        )
        send_vals = {"id": media_id}
        if category == "document" and attachment.name:
            send_vals["filename"] = attachment.name
        return category, send_vals

    def _handle_error(self, failure_type="unknown", failure_reason="", error_code=False):
        self.ensure_one()
        state = "bounced" if error_code in BOUNCED_ERROR_CODES else "error"
        self.write(
            {
                "state": state,
                "failure_type": failure_type,
                "failure_reason": (failure_reason or "")[:500],
            }
        )

    def _post_message_in_active_channel(self):
        for msg in self:
            if not msg.wa_account_id or not msg.mobile_number_formatted or not msg.mail_message_id:
                continue
            if msg.mail_message_id.model == "discuss.channel":
                continue
            channel = msg.wa_account_id._find_active_channel(msg.mobile_number_formatted)
            if channel and channel.whatsapp_channel_active:
                channel.sudo().with_context(
                    whatsapp_inbound=True, mail_create_nosubscribe=True
                ).message_post(
                    body=msg.mail_message_id.body,
                    author_id=msg.mail_message_id.author_id.id,
                    message_type="whatsapp_message",
                    subtype_xmlid="mail.mt_comment",
                )

    def _send_message(self, with_commit=False):
        for msg in self:
            if msg.state != "outgoing":
                continue
            account = msg.wa_account_id
            if not account:
                msg._handle_error("account", _("No WhatsApp Business Account configured."))
                continue
            formatted = format_wa_phone(msg.mobile_number, force_format="WHATSAPP")
            if not formatted:
                msg._handle_error("phone_invalid", _("Invalid recipient phone number."))
                continue
            if msg._is_phone_blacklisted_or_blocked(msg.mobile_number, account):
                msg._handle_error(
                    "blacklisted", _("Recipient phone number is blacklisted or blocked.")
                )
                continue

            api_client = WhatsAppApi(account)
            try:
                if msg.wa_template_id:
                    tpl = msg.wa_template_id
                    if tpl.status != "approved" or tpl.quality == "red":
                        msg._handle_error("template", _("Template is not approved for sending."))
                        continue
                    record = None
                    if (
                        msg.mail_message_id
                        and msg.mail_message_id.model
                        and msg.mail_message_id.res_id
                    ):
                        record = (
                            self.env[msg.mail_message_id.model]
                            .browse(msg.mail_message_id.res_id)
                            .exists()
                        )
                    send_vals = tpl._get_send_template_vals(record, msg)
                    uid = api_client.send_whatsapp(formatted, "template", send_vals)
                elif msg.wa_interactive_id:
                    attachment = (
                        msg.mail_message_id.attachment_ids[:1] if msg.mail_message_id else False
                    )
                    send_vals = msg.wa_interactive_id._prepare_send_values(attachment, account)
                    uid = api_client.send_whatsapp(formatted, "interactive", send_vals)
                else:
                    attachment = (
                        msg.mail_message_id.attachment_ids[:1] if msg.mail_message_id else False
                    )
                    if attachment:
                        cat, send_vals = msg._prepare_attachment_vals(attachment, account)
                        uid = api_client.send_whatsapp(formatted, cat, send_vals)
                    else:
                        from odoo.tools import html2plaintext

                        plain = (
                            html2plaintext(msg.mail_message_id.body or "").strip()
                            if msg.mail_message_id
                            else ""
                        )
                        uid = api_client.send_whatsapp(formatted, "text", {"body": plain or " "})
            except WhatsAppError as exc:
                msg._handle_error(exc.failure_type, exc.error_message, exc.error_code)
                continue

            msg.write(
                {
                    "msg_uid": uid,
                    "mobile_number_formatted": formatted,
                    "state": "sent",
                    "failure_type": False,
                    "failure_reason": False,
                }
            )
            msg._post_message_in_active_channel()

    def _update_message_fetched_seen(self):
        for msg in self:
            mail_msg = msg.mail_message_id
            if not mail_msg or mail_msg.model != "discuss.channel" or not mail_msg.res_id:
                continue
            channel = self.env["discuss.channel"].sudo().browse(mail_msg.res_id).exists()
            if not channel or channel.channel_type != "whatsapp" or not channel.whatsapp_partner_id:
                continue
            wa_partner = channel.whatsapp_partner_id
            member = channel.channel_member_ids.filtered(
                lambda m, wp=wa_partner: m.partner_id == wp
            )[:1]
            if not member:
                continue
            if msg.state == "read":
                member.sudo()._set_last_seen_message(mail_msg)

    def _process_statuses(self, value):
        for status_obj in value.get("statuses") or []:
            msg_uid = status_obj.get("id")
            raw_state = (status_obj.get("status") or "").lower()
            if not msg_uid:
                continue
            wa_msg = self.sudo().search([("msg_uid", "=", msg_uid)], limit=1)
            if not wa_msg:
                continue
            if raw_state in ("sent", "delivered", "read"):
                wa_msg.write({"state": raw_state})
                if raw_state in ("delivered", "read"):
                    wa_msg._update_message_fetched_seen()
            elif raw_state == "failed":
                errs = status_obj.get("errors") or [{}]
                first = errs[0] or {}
                code = first.get("code")
                reason = first.get("message") or first.get("title") or _("Delivery failed.")
                wa_msg._handle_error("whatsapp_recoverable", reason, code)

    @api.autovacuum
    def _gc_whatsapp_messages(self):
        cutoff = fields.Datetime.now() - timedelta(days=15)
        old = self.search(
            [
                ("state", "not in", ["outgoing", "error", "cancel"]),
                ("create_date", "<", cutoff),
            ]
        )
        old.unlink()
