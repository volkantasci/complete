# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import secrets
import string

from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..tools.whatsapp_api import WhatsAppApi, WhatsAppError
from ..tools.whatsapp_utils import format_wa_phone


def _generate_verify_token():
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(8))


class WhatsAppAccount(models.Model):
    _name = "whatsapp.account"
    _description = "WhatsApp Business Account"
    _inherit = ["mail.thread"]

    _phone_uid_unique = models.Constraint(
        "UNIQUE(phone_uid)",
        "Phone Number ID must be unique across accounts.",
    )

    name = fields.Char(required=True, string="Name", tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    app_uid = fields.Char(string="App ID", required=True, tracking=True)
    app_secret = fields.Char(
        string="App Secret",
        groups="whatsapp.group_whatsapp_admin",
    )
    account_uid = fields.Char(
        string="WhatsApp Business Account ID",
        required=True,
        tracking=True,
    )
    phone_uid = fields.Char(string="Phone Number ID", required=True, tracking=True)
    token = fields.Char(
        string="Access Token",
        groups="whatsapp.group_whatsapp_admin",
    )
    phone_number = fields.Char(string="Phone Number", readonly=True, copy=False)
    webhook_verify_token = fields.Char(
        string="Webhook Verify Token",
        compute="_calc_webhook_verify_token",
        store=True,
        readonly=False,
        groups="whatsapp.group_whatsapp_admin",
    )
    callback_url = fields.Char(
        string="Callback URL",
        compute="_calc_callback_url",
    )
    debug_logging = fields.Boolean(string="Debug Logging", default=False)
    is_sandbox = fields.Boolean(
        string="Sandbox Mode",
        default=False,
        help="Simulate credential checks, template approval, and outbound delivery locally.",
    )
    allowed_company_ids = fields.Many2many(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        string="Allowed companies",
    )
    notify_user_ids = fields.Many2many(
        comodel_name="res.users",
        default=lambda self: (
            self.env.user
            if self.env.user.active and not self.env.user.share
            else self.env.ref("base.user_admin", raise_if_not_found=False)
        ),
        domain=[("share", "=", False)],
        required=True,
        string="Default Users",
        tracking=True,
    )
    templates_count = fields.Integer(string="Templates", compute="_calc_counts")
    blocklist_count = fields.Integer(string="Blocked Recipients", compute="_calc_counts")

    @api.constrains("notify_user_ids")
    def _validate_notify_users(self):
        for account in self:
            if not account.notify_user_ids:
                raise ValidationError(
                    _("At least one default user must be configured to receive inbound chats.")
                )

    @api.constrains("app_secret", "token")
    def _validate_credentials_present(self):
        for account in self.sudo():
            if not account.app_secret or not account.token:
                raise ValidationError(
                    _("Both App Secret and Access Token are required for a WhatsApp Account.")
                )

    @api.depends("phone_uid")
    def _calc_webhook_verify_token(self):
        for account in self:
            if not account.webhook_verify_token:
                account.webhook_verify_token = _generate_verify_token()

    def _calc_callback_url(self):
        for account in self:
            base = account.get_base_url().rstrip("/")
            account.callback_url = f"{base}/whatsapp/webhook"

    def _calc_counts(self):
        Template = self.env["whatsapp.template"]
        Blocklist = self.env["whatsapp.blocklist"]
        for account in self:
            account.templates_count = Template.search_count([("wa_account_id", "=", account.id)])
            account.blocklist_count = Blocklist.search_count([("wa_account_id", "=", account.id)])

    def _add_ir_log(self, func_name, message):
        self.env["ir.logging"].sudo().create(
            {
                "name": f"whatsapp.account({self.id})",
                "type": "server",
                "level": "INFO",
                "dbname": self.env.cr.dbname,
                "message": message,
                "path": "whatsapp",
                "func": func_name,
                "line": "0",
            }
        )

    def button_test_connection(self):
        self.ensure_one()
        api_client = WhatsAppApi(self)
        try:
            data = api_client.test_connection()
        except WhatsAppError as exc:
            raise UserError(exc.error_message) from exc
        display_phone = data.get("display_phone_number")
        if display_phone and display_phone != self.phone_number:
            self.sudo().write({"phone_number": display_phone})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Connection Successful"),
                "message": _(
                    "Credentials verified for %(name)s (%(phone)s).",
                    name=self.name,
                    phone=self.phone_number or self.phone_uid,
                ),
                "type": "success",
                "sticky": False,
            },
        }

    def button_sync_whatsapp_account_templates(self):
        self.ensure_one()
        api_client = WhatsAppApi(self)
        try:
            payload = api_client.sync_templates()
        except WhatsAppError as exc:
            raise UserError(exc.error_message) from exc
        if self.is_sandbox:
            pending_templates = self.env["whatsapp.template"].search(
                [("wa_account_id", "=", self.id), ("status", "=", "pending")]
            )
            for tpl in pending_templates:
                tpl.write(
                    {
                        "status": "approved",
                        "quality": "green",
                        "wa_template_uid": tpl.wa_template_uid or f"wa_tpl_sandbox_{tpl.id}",
                    }
                )
        else:
            Template = self.env["whatsapp.template"]
            for item in payload.get("data") or []:
                uid = str(item.get("id") or "")
                existing = Template.search(
                    [("wa_account_id", "=", self.id), ("wa_template_uid", "=", uid)],
                    limit=1,
                )
                status = (item.get("status") or "").lower()
                if existing and status:
                    existing.write({"status": status})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Templates Synchronized"),
                "message": _("Templates for %(name)s are up to date.", name=self.name),
                "type": "success",
                "sticky": False,
            },
        }

    def action_debug(self):
        self.write({"debug_logging": True})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Debug Logging Enabled"),
                "message": _(
                    "API request logging is active. Automatic media downloads are paused "
                    "while debug logging is turned on."
                ),
                "type": "warning",
                "sticky": False,
            },
        }

    def action_stop_debug(self):
        self.write({"debug_logging": False})
        return True

    def action_open_templates(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("whatsapp.action_whatsapp_template")
        action["domain"] = [("wa_account_id", "=", self.id)]
        action["context"] = {"default_wa_account_id": self.id}
        return action

    def action_open_blocklist(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("whatsapp.action_whatsapp_blocklist")
        action["domain"] = [("wa_account_id", "=", self.id)]
        action["context"] = {"default_wa_account_id": self.id}
        return action

    def _format_incoming_from_number(self, raw_number):
        if not raw_number:
            return ""
        candidate = raw_number if str(raw_number).startswith("+") else f"+{raw_number}"
        formatted = format_wa_phone(candidate, force_format="WHATSAPP")
        return formatted or "".join(ch for ch in str(raw_number) if ch.isdigit())

    def _find_active_channel(
        self, sender_mobile_formatted, sender_name=False, create_if_not_found=False
    ):
        self.ensure_one()
        Channel = self.env["discuss.channel"].sudo()
        channel = Channel.search(
            [
                ("channel_type", "=", "whatsapp"),
                ("whatsapp_number", "=", sender_mobile_formatted),
                ("wa_account_id", "=", self.id),
            ],
            order="id desc",
            limit=1,
        )
        if channel or not create_if_not_found:
            return channel
        return Channel._get_whatsapp_channel(
            whatsapp_number=sender_mobile_formatted,
            wa_account_id=self,
            sender_name=sender_name,
            create_if_not_found=True,
        )

    def _find_active_channel_from_identifiers(
        self, sender_mobile_formatted, sender_name=False, create_if_not_found=False
    ):
        return self._find_active_channel(
            sender_mobile_formatted,
            sender_name=sender_name,
            create_if_not_found=create_if_not_found,
        )

    def _process_messages(self, value):
        self.ensure_one()
        Message = self.env["whatsapp.message"].sudo()
        contacts_by_wa = {
            c.get("wa_id"): (c.get("profile") or {}).get("name")
            for c in (value.get("contacts") or [])
            if c.get("wa_id")
        }
        for msg_data in value.get("messages") or []:
            msg_uid = msg_data.get("id")
            if msg_uid and Message.search_count([("msg_uid", "=", msg_uid)]):
                continue
            raw_from = msg_data.get("from") or ""
            sender_formatted = self._format_incoming_from_number(raw_from)
            sender_name = contacts_by_wa.get(raw_from) or f"+{sender_formatted}"
            msg_type = msg_data.get("type") or "text"
            parent_uid = (msg_data.get("context") or {}).get("id")

            # Handle inbound emoji reaction
            if msg_type == "reaction":
                react = msg_data.get("reaction") or {}
                target_uid = react.get("message_id")
                emoji = react.get("emoji") or ""
                target_wa = Message.search([("msg_uid", "=", target_uid)], limit=1)
                if target_wa and target_wa.mail_message_id:
                    partner = (
                        self.env["res.partner"]
                        .sudo()
                        ._find_or_create_from_number(f"+{sender_formatted}", sender_name)
                    )
                    action = "add" if emoji else "remove"
                    if emoji:
                        target_wa.mail_message_id.sudo()._message_reaction(
                            emoji, action, partner, self.env["mail.guest"]
                        )
                continue

            body_text = ""
            if msg_type == "text":
                body_text = (msg_data.get("text") or {}).get("body") or ""
            elif msg_type == "button":
                body_text = (msg_data.get("button") or {}).get("text") or ""
            elif msg_type == "interactive":
                inter = msg_data.get("interactive") or {}
                reply = inter.get("button_reply") or inter.get("list_reply") or {}
                body_text = reply.get("title") or reply.get("id") or ""
            elif msg_type == "location":
                loc = msg_data.get("location") or {}
                loc_name = loc.get("name") or _("Location")
                lat = loc.get("latitude", "")
                lng = loc.get("longitude", "")
                body_text = f"{loc_name} ({lat}, {lng})"
            elif msg_type in ("image", "video", "audio", "document"):
                media_obj = msg_data.get(msg_type) or {}
                body_text = media_obj.get("caption") or f"[{msg_type.title()}]"

            channel = (
                self.env["discuss.channel"]
                .sudo()
                ._get_whatsapp_channel(
                    whatsapp_number=sender_formatted,
                    wa_account_id=self,
                    sender_name=sender_name,
                    create_if_not_found=True,
                    parent_msg_uid=parent_uid,
                )
            )
            wa_partner = channel.whatsapp_partner_id
            mail_msg = channel.with_context(
                whatsapp_inbound=True, mail_create_nosubscribe=True
            ).message_post(
                body=Markup("<p>%s</p>") % escape(body_text or _("(Empty message)")),
                author_id=wa_partner.id if wa_partner else False,
                message_type="whatsapp_message",
                subtype_xmlid="mail.mt_comment",
            )
            wa_msg = Message.create(
                {
                    "mobile_number": f"+{sender_formatted}",
                    "mobile_number_formatted": sender_formatted,
                    "message_type": "inbound",
                    "state": "received",
                    "msg_uid": msg_uid,
                    "wa_account_id": self.id,
                    "mail_message_id": mail_msg.id,
                }
            )
            channel.sudo().write({"last_wa_mail_message_id": mail_msg.id})
            wa_msg._handle_inbound_opt_out_opt_in(body_text)

    @api.model
    def _seed_demo_conversations(self):
        """Populate realistic demo Discuss WhatsApp threads, messages, and Partner Chatter items."""
        from datetime import timedelta
        from pathlib import Path

        account = self.env.ref("whatsapp.demo_wa_account_studio", raise_if_not_found=False)
        if not account:
            return
        admin = self.env.ref("base.user_admin", raise_if_not_found=False)
        brandon = self.env.ref("base.res_partner_address_15", raise_if_not_found=False)
        if not brandon:
            brandon = (
                self.env["res.partner"]
                .sudo()
                .create({"name": "Brandon Freeman", "phone": "+1 650 253 0000"})
            )
        elif not brandon.phone:
            brandon.sudo().write({"phone": "+1 650 253 0000"})

        anita = self.env["res.partner"].sudo().search([("name", "=", "Anita Oliver")], limit=1)
        anita_img = False
        if "hr.employee" in self.env:
            emp_anita = (
                self.env["hr.employee"].sudo().search([("name", "=", "Anita Oliver")], limit=1)
            )
            if emp_anita:
                if emp_anita.work_contact_id and not anita:
                    anita = emp_anita.work_contact_id
                anita_img = emp_anita.image_1920
        if not anita_img:
            fallback_partner = self.env.ref("base.res_partner_address_16", raise_if_not_found=False)
            if fallback_partner and fallback_partner.image_1920:
                anita_img = fallback_partner.image_1920
        if not anita:
            anita_vals = {"name": "Anita Oliver", "phone": "+1 555 882 9410"}
            if anita_img:
                anita_vals["image_1920"] = anita_img
            anita = self.env["res.partner"].sudo().create(anita_vals)
        elif anita_img and not anita.image_1920:
            anita.sudo().write({"image_1920": anita_img})

        tpl_delivery = self.env.ref(
            "whatsapp.demo_wa_tpl_delivery_update", raise_if_not_found=False
        )
        tpl_showroom = self.env.ref(
            "whatsapp.demo_wa_tpl_showroom_invite", raise_if_not_found=False
        )
        tpl_reviver = self.env.ref(
            "whatsapp.whatsapp_template_conversation_reviver", raise_if_not_found=False
        )
        if tpl_reviver and not tpl_reviver.wa_account_id:
            tpl_reviver.sudo().write({"wa_account_id": account.id})

        # Ensure Order Delivery Update variables map cleanly to Contact fields + sample free text
        if tpl_delivery:
            for var in tpl_delivery.variable_ids:
                if var.line_type == "header":
                    var.write(
                        {
                            "field_type": "field",
                            "field_name": "name",
                            "demo_value": "Azure Interior",
                        }
                    )
                elif var.line_type == "body" and var.name == "{{1}}":
                    var.write(
                        {
                            "field_type": "field",
                            "field_name": "name",
                            "demo_value": "Brandon Freeman",
                        }
                    )
                elif var.line_type == "body" and var.name == "{{2}}":
                    var.write({"field_type": "free_text", "demo_value": "SO-2026-0418"})
                elif var.line_type == "body" and var.name == "{{3}}":
                    var.write({"field_type": "free_text", "demo_value": "Thursday, 14:00"})
                elif var.line_type == "button":
                    var.write({"field_type": "free_text", "demo_value": "SO-2026-0418"})

        Channel = self.env["discuss.channel"].sudo().with_context(install_mode=True)
        Msg = self.env["whatsapp.message"].sudo()
        admin_pid = admin.partner_id.id if admin else self.env.user.partner_id.id

        # 1. Active (<24h) Discuss WhatsApp Channel for Brandon Freeman
        active_ch = Channel.create(
            {
                "name": "Brandon Freeman (demo)",
                "channel_type": "whatsapp",
                "whatsapp_number": "16502530000",
                "whatsapp_partner_id": brandon.id,
                "wa_account_id": account.id,
                "channel_member_ids": [
                    (0, 0, {"partner_id": brandon.id}),
                    (0, 0, {"partner_id": admin_pid}),
                ],
            }
        )
        def _post_demo_entry(target, html_text, sender_pid, att_ids=None, extra_ctx=None):
            ctx = {"whatsapp_inbound": True, "mail_create_nosubscribe": True}
            if extra_ctx:
                ctx.update(extra_ctx)
            post_kwargs = {
                "body": Markup(html_text),
                "author_id": sender_pid,
                "message_type": "whatsapp_message",
                "subtype_xmlid": "mail.mt_comment",
            }
            if att_ids:
                post_kwargs["attachment_ids"] = att_ids
            return target.sudo().with_context(**ctx).message_post(**post_kwargs)

        m1 = _post_demo_entry(
            active_ch,
            "<p>Hi! I just received the delivery update for SO-2026-0418. "
            "Can we move delivery to 15:30 instead of 14:00?</p>",
            brandon.id,
        )
        Msg.create(
            {
                "mobile_number": "+1 650 253 0000",
                "message_type": "inbound",
                "state": "received",
                "wa_account_id": account.id,
                "mail_message_id": m1.id,
            }
        )

        # Attach demo delivery card image on outbound agent reply
        card_path = Path(__file__).resolve().parent.parent / "static/src/img/demo_delivery_card.png"
        att_ids = []
        if card_path.is_file():
            att = (
                self.env["ir.attachment"]
                .sudo()
                .create(
                    {
                        "name": "delivery_window_card.png",
                        "raw": card_path.read_bytes(),
                        "mimetype": "image/png",
                        "res_model": "discuss.channel",
                        "res_id": active_ch.id,
                    }
                )
            )
            att_ids.append(att.id)
        m2 = _post_demo_entry(
            active_ch,
            "<p>Of course, Brandon! I have updated the courier window to "
            "15:30–16:00 and attached the revised delivery slip.</p>",
            admin_pid,
            att_ids=att_ids,
            extra_ctx={"whatsapp_skip_outbound_create": True},
        )
        wa_m2 = Msg.create(
            {
                "mobile_number": "+1 650 253 0000",
                "message_type": "outbound",
                "state": "read",
                "wa_account_id": account.id,
                "mail_message_id": m2.id,
            }
        )
        wa_m2._update_message_fetched_seen()

        m3 = _post_demo_entry(
            active_ch,
            "<p>Thank you so much, that works perfectly!</p>",
            brandon.id,
        )
        Msg.create(
            {
                "mobile_number": "+1 650 253 0000",
                "message_type": "inbound",
                "state": "received",
                "wa_account_id": account.id,
                "mail_message_id": m3.id,
            }
        )
        active_ch.write({"last_wa_mail_message_id": m3.id})
        admin_active_member = active_ch.channel_member_ids.filtered(
            lambda m: m.partner_id.id == admin_pid
        )[:1]
        if admin_active_member:
            admin_active_member.sudo().write(
                {"seen_message_id": m3.id, "new_message_separator": m3.id + 1}
            )

        # 2. Expired (>24h) Discuss WhatsApp Channel for Anita Oliver
        expired_ch = Channel.create(
            {
                "name": "Anita Oliver (15558829410)",
                "channel_type": "whatsapp",
                "whatsapp_number": "15558829410",
                "whatsapp_partner_id": anita.id,
                "wa_account_id": account.id,
                "channel_member_ids": [
                    (0, 0, {"partner_id": anita.id}),
                    (0, 0, {"partner_id": admin_pid}),
                ],
            }
        )
        me1 = _post_demo_entry(
            expired_ch,
            "<p>Hello, could you send me the catalog for the upcoming autumn showcase?</p>",
            anita.id,
        )
        past_dt = fields.Datetime.now() - timedelta(hours=36)
        self.env.cr.execute(
            "UPDATE mail_message SET create_date = %s, date = %s WHERE id = %s",
            (past_dt, past_dt, me1.id),
        )
        me1.invalidate_recordset(["create_date", "date"])
        expired_ch.write({"last_wa_mail_message_id": me1.id})
        admin_expired_member = expired_ch.channel_member_ids.filtered(
            lambda m: m.partner_id.id == admin_pid
        )[:1]
        if admin_expired_member:
            admin_expired_member.sudo().write(
                {"seen_message_id": me1.id, "new_message_separator": me1.id + 1}
            )
        Msg.create(
            {
                "mobile_number": "+1 555 882 9410",
                "message_type": "inbound",
                "state": "received",
                "wa_account_id": account.id,
                "mail_message_id": me1.id,
            }
        )

        # 3. Partner Chatter WhatsApp messages on Brandon Freeman + varied state log entries
        sample_specs = [
            (
                "<p><strong>Delivery update for Brandon Freeman</strong></p>"
                "<p>Hello Brandon Freeman, your shipment <b>SO-2026-0418</b> "
                "is scheduled to arrive on <i>Thursday, 14:00</i>.</p>",
                "+1 650 253 0000",
                "read",
                tpl_delivery,
                False,
            ),
            (
                "<p>Hi Brandon Freeman, join us at our showroom preview "
                "hosted by Mitchell Admin this Friday!</p>",
                "+1 650 253 0000",
                "delivered",
                tpl_showroom,
                False,
            ),
            (
                "<p>Reminder: showroom preview starts at 10:00 AM.</p>",
                "+1 650 253 0000",
                "outgoing",
                tpl_delivery,
                False,
            ),
        ]
        for html_body, phone_str, st, tpl, err_txt in sample_specs:
            pmsg = _post_demo_entry(brandon, html_body, admin_pid)
            Msg.create(
                {
                    "mobile_number": phone_str,
                    "message_type": "outbound",
                    "state": st,
                    "wa_template_id": tpl.id if tpl else False,
                    "wa_account_id": account.id,
                    "mail_message_id": pmsg.id,
                    "failure_reason": err_txt,
                }
            )
        # Additional Sent and recoverable Failed entries for Messages List & Retry verification
        Msg.create(
            {
                "mobile_number": "+1 555 882 9410",
                "message_type": "outbound",
                "state": "sent",
                "wa_template_id": tpl_delivery.id if tpl_delivery else False,
                "wa_account_id": account.id,
            }
        )
        Msg.create(
            {
                "mobile_number": "+1 555 882 9410",
                "message_type": "outbound",
                "state": "error",
                "failure_type": "whatsapp_recoverable",
                "failure_reason": "Temporary gateway timeout — click Retry to resend.",
                "wa_template_id": tpl_delivery.id if tpl_delivery else False,
                "wa_account_id": account.id,
            }
        )
        cron = self.env.ref("whatsapp.ir_cron_send_whatsapp_queue", raise_if_not_found=False)
        if cron:
            cron.sudo().write({"nextcall": fields.Datetime.now() + timedelta(hours=1)})
