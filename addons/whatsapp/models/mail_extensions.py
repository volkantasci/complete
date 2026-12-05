# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from markupsafe import Markup, escape
from odoo import _, api, fields, models, tools
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError, ValidationError

from ..tools.whatsapp_utils import attachment_wa_category, format_wa_phone


class DiscussChannelWhatsApp(models.Model):
    _inherit = "discuss.channel"

    channel_type = fields.Selection(
        selection_add=[("whatsapp", "WhatsApp")],
        ondelete={"whatsapp": "cascade"},
    )
    whatsapp_number = fields.Char(string="Phone Number")
    last_wa_mail_message_id = fields.Many2one(
        "mail.message",
        string="Last Inbound WhatsApp Message",
        index=True,
        ondelete="set null",
    )
    whatsapp_partner_id = fields.Many2one(
        "res.partner",
        string="WhatsApp Contact",
        index=True,
    )
    wa_account_id = fields.Many2one(
        "whatsapp.account",
        string="WhatsApp Account",
        index=True,
    )
    whatsapp_channel_valid_until = fields.Datetime(
        string="WhatsApp Valid Until",
        compute="_calc_whatsapp_window",
    )
    whatsapp_channel_active = fields.Boolean(
        string="WhatsApp Channel Active",
        compute="_calc_whatsapp_window",
    )
    whatsapp_channel_blocked = fields.Boolean(
        string="WhatsApp Channel Blocked",
        compute="_calc_whatsapp_blocked",
    )

    @api.constrains("channel_type", "whatsapp_number")
    def _check_whatsapp_number_required(self):
        for ch in self:
            if ch.channel_type == "whatsapp" and not ch.whatsapp_number:
                raise ValidationError(_("WhatsApp channels require a recipient phone number."))

    @api.depends("last_wa_mail_message_id.create_date")
    def _calc_whatsapp_window(self):
        now = fields.Datetime.now()
        for ch in self:
            if (
                ch.channel_type == "whatsapp"
                and ch.last_wa_mail_message_id
                and ch.last_wa_mail_message_id.create_date
            ):
                valid_until = ch.last_wa_mail_message_id.create_date + timedelta(hours=24)
                ch.whatsapp_channel_valid_until = valid_until
                ch.whatsapp_channel_active = now < valid_until
            else:
                ch.whatsapp_channel_valid_until = False
                ch.whatsapp_channel_active = False

    @api.depends("whatsapp_number", "wa_account_id")
    def _calc_whatsapp_blocked(self):
        Msg = self.env["whatsapp.message"]
        for ch in self:
            if ch.channel_type == "whatsapp" and ch.whatsapp_number:
                ch.whatsapp_channel_blocked = Msg._is_phone_blacklisted_or_blocked(
                    f"+{ch.whatsapp_number.lstrip('+')}", ch.wa_account_id
                )
            else:
                ch.whatsapp_channel_blocked = False

    @api.model
    def _types_allowing_seen_infos(self):
        return super()._types_allowing_seen_infos() + ["whatsapp"]

    def _store_channel_fields(self, res: Store.FieldList):
        super()._store_channel_fields(res)

        def is_wa(ch):
            return ch.channel_type == "whatsapp"

        res.attr("whatsapp_number", predicate=is_wa)
        res.attr("whatsapp_channel_valid_until", predicate=is_wa)
        res.attr("whatsapp_channel_active", predicate=is_wa)
        res.attr("whatsapp_channel_blocked", predicate=is_wa)
        res.one("whatsapp_partner_id", ["name", "write_date"], predicate=is_wa)
        res.attr(
            "wa_account_name",
            value=lambda ch: ch.wa_account_id.name if ch.wa_account_id else "",
            predicate=is_wa,
        )

    def message_post(self, **kwargs):
        if (
            len(self) == 1
            and self.channel_type == "whatsapp"
            and not self.env.context.get("whatsapp_inbound")
            and kwargs.get("message_type") != "notification"
        ):
            if self.whatsapp_channel_blocked:
                raise UserError(_("Cannot send messages to a blocked WhatsApp contact."))
            if not self.whatsapp_channel_active and not self.env.context.get(
                "whatsapp_template_send"
            ):
                raise UserError(
                    _(
                        "Cannot send free-form replies because the 24-hour customer care window "
                        "has expired. Use an approved template to revive the conversation."
                    )
                )
            body = kwargs.get("body") or ""
            att_ids = kwargs.get("attachment_ids") or []
            # Audio + text splitting rule (R12)
            if body and tools.html2plaintext(str(body)).strip() and att_ids:
                atts = self.env["ir.attachment"].sudo().browse(att_ids)
                audio_atts = atts.filtered(lambda a: attachment_wa_category(a.mimetype) == "audio")
                if audio_atts:
                    text_kwargs = dict(kwargs, attachment_ids=[], message_type="whatsapp_message")
                    first_msg = super().message_post(**text_kwargs)
                    self._create_outbound_wa_message(first_msg)
                    audio_kwargs = dict(
                        kwargs,
                        body="",
                        attachment_ids=audio_atts.ids,
                        message_type="whatsapp_message",
                    )
                    audio_msg = super().message_post(**audio_kwargs)
                    self._create_outbound_wa_message(audio_msg)
                    return audio_msg
            kwargs["message_type"] = "whatsapp_message"
            msg = super().message_post(**kwargs)
            if not self.env.context.get("whatsapp_skip_outbound_create"):
                self._create_outbound_wa_message(msg)
            return msg
        return super().message_post(**kwargs)

    def _create_outbound_wa_message(self, mail_msg, wa_interactive=False):
        self.ensure_one()
        wa_msg = (
            self.env["whatsapp.message"]
            .sudo()
            .create(
                {
                    "mobile_number": f"+{self.whatsapp_number.lstrip('+')}",
                    "mobile_number_formatted": self.whatsapp_number.lstrip("+"),
                    "message_type": "outbound",
                    "state": "outgoing",
                    "wa_account_id": self.wa_account_id.id,
                    "wa_interactive_id": wa_interactive.id if wa_interactive else False,
                    "mail_message_id": mail_msg.id,
                }
            )
        )
        wa_msg._send()
        return wa_msg

    @api.model
    def _get_whatsapp_channel(
        self,
        whatsapp_number,
        wa_account_id,
        sender_name=False,
        create_if_not_found=False,
        related_message=False,
        parent_msg_uid=False,
    ):
        formatted = format_wa_phone(
            whatsapp_number if str(whatsapp_number).startswith("+") else f"+{whatsapp_number}",
            force_format="WHATSAPP",
        ) or "".join(ch for ch in str(whatsapp_number) if ch.isdigit())

        # Match existing channel via reply parent or active recent channel
        existing = self.sudo().search(
            [
                ("channel_type", "=", "whatsapp"),
                ("whatsapp_number", "=", formatted),
                ("wa_account_id", "=", wa_account_id.id),
            ],
            order="id desc",
            limit=1,
        )
        if existing:
            return existing
        if not create_if_not_found:
            return self.browse()

        # Find recent outbound template message for responsible routing & cross-link note
        recent_cutoff = fields.Datetime.now() - timedelta(days=15)
        recent_wa = (
            self.env["whatsapp.message"]
            .sudo()
            .search(
                [
                    ("mobile_number_formatted", "=", formatted),
                    ("wa_account_id", "=", wa_account_id.id),
                    ("wa_template_id", "!=", False),
                    ("state", "not in", ["error", "bounced", "cancel"]),
                    ("create_date", ">=", recent_cutoff),
                ],
                order="id desc",
                limit=1,
            )
        )
        origin_mail = related_message or (recent_wa.mail_message_id if recent_wa else False)
        origin_record = False
        if (
            origin_mail
            and origin_mail.model
            and origin_mail.res_id
            and origin_mail.model != "discuss.channel"
        ):
            if origin_mail.model in self.env:
                origin_record = (
                    self.env[origin_mail.model].sudo().browse(origin_mail.res_id).exists()
                )

        partner = (
            self.env["res.partner"].sudo()._find_or_create_from_number(f"+{formatted}", sender_name)
        )
        responsibles = self.env["res.partner"]._whatsapp_get_responsible(
            related_message=origin_mail,
            related_record=origin_record,
            whatsapp_account=wa_account_id,
        )
        member_partner_ids = list(
            dict.fromkeys([partner.id] + responsibles.mapped("partner_id").ids)
        )
        channel_name = f"{partner.name} ({formatted})"
        channel = (
            self.sudo()
            .with_context(install_mode=True)
            .create(
                {
                    "name": channel_name,
                    "channel_type": "whatsapp",
                    "whatsapp_number": formatted,
                    "whatsapp_partner_id": partner.id,
                    "wa_account_id": wa_account_id.id,
                    "channel_member_ids": [
                        (0, 0, {"partner_id": pid}) for pid in member_partner_ids
                    ],
                }
            )
        )
        if origin_record:
            note_to_ch = Markup("<p>%s</p>") % escape(
                _("Customer replied to message from %(doc)s.", doc=origin_record.display_name)
            )
            channel.sudo().with_context(whatsapp_inbound=True).message_post(
                body=note_to_ch, message_type="notification", subtype_xmlid="mail.mt_note"
            )
            note_to_doc = Markup("<p>%s</p>") % escape(
                _("A WhatsApp conversation was opened in Discuss: %(ch)s.", ch=channel.name)
            )
            origin_record.sudo().message_post(
                body=note_to_doc, message_type="notification", subtype_xmlid="mail.mt_note"
            )
        return channel

    @api.model
    def _get_whatsapp_channel_from_identifiers(self, whatsapp_number, wa_account_id, **kwargs):
        return self._get_whatsapp_channel(whatsapp_number, wa_account_id, **kwargs)


class DiscussChannelMemberWhatsApp(models.Model):
    _inherit = "discuss.channel.member"

    def unlink(self):
        self._unlink_except_whatsapp_channel_owner()
        return super().unlink()

    def _unlink_except_whatsapp_channel_owner(self):
        if self.env.is_superuser() or self.env.context.get("wa_allow_owner_leave"):
            return
        for member in self:
            ch = member.channel_id
            if ch.channel_type != "whatsapp":
                continue
            if member.partner_id == ch.whatsapp_partner_id:
                continue
            wa_partner = ch.whatsapp_partner_id
            other_internal = (ch.channel_member_ids - member).filtered(
                lambda m, wp=wa_partner: (
                    m.partner_id != wp
                    and any(not u.share for u in m.partner_id.user_ids)
                )
            )
            if not other_internal:
                raise UserError(
                    _(
                        "You are the last internal member of this WhatsApp conversation. "
                        "Add another teammate or delete the channel instead of leaving."
                    )
                )

    @api.autovacuum
    def _gc_unpin_whatsapp_channels(self):
        now = fields.Datetime.now()
        read_cutoff = now - timedelta(days=1)
        unread_cutoff = now - timedelta(days=5)
        members = self.search(
            [
                ("channel_id.channel_type", "=", "whatsapp"),
                ("unpin_dt", "=", False),
            ]
        )
        to_unpin = self.browse()
        for mem in members:
            last_dt = mem.last_interest_dt or mem.create_date
            if not last_dt:
                continue
            if not mem.message_unread_counter and last_dt < read_cutoff:
                to_unpin |= mem
            elif mem.message_unread_counter and last_dt < unread_cutoff:
                to_unpin |= mem
        if to_unpin:
            to_unpin.write({"unpin_dt": now})


class MailMessageWhatsApp(models.Model):
    _inherit = "mail.message"

    message_type = fields.Selection(
        selection_add=[("whatsapp_message", "WhatsApp")],
        ondelete={"whatsapp_message": "set default"},
    )
    wa_message_ids = fields.One2many(
        "whatsapp.message",
        "mail_message_id",
        string="WhatsApp Messages",
    )

    def _store_extra_fields(self, res: Store.FieldList, *, format_reply):
        super()._store_extra_fields(res, format_reply=format_reply)
        res.attr(
            "whatsappStatus",
            value=lambda m: m.wa_message_ids[:1].state if m.wa_message_ids else False,
        )

    def _post_whatsapp_reaction(self, content, action):
        self.ensure_one()
        wa_msg = self.wa_message_ids[:1]
        if not wa_msg or not wa_msg.msg_uid or not wa_msg.wa_account_id:
            return
        from ..tools.whatsapp_api import WhatsAppApi, WhatsAppError

        api_client = WhatsAppApi(wa_msg.wa_account_id)
        try:
            api_client.send_whatsapp(
                wa_msg.mobile_number_formatted,
                "reaction",
                {"message_id": wa_msg.msg_uid, "emoji": content if action == "add" else ""},
            )
        except WhatsAppError:
            pass

    def _message_reaction(self, content, action, partner, guest, store: Store = None):
        if (
            len(self) == 1
            and self.message_type == "whatsapp_message"
            and action == "add"
            and partner
        ):
            # Enforce single emoji reaction per partner on WhatsApp messages (R13)
            other_reactions = self.reaction_ids.filtered(
                lambda r: r.partner_id == partner and r.content != content
            )
            if other_reactions:
                other_reactions.unlink()
        res = super()._message_reaction(content, action, partner, guest, store=store)
        if (
            len(self) == 1
            and self.message_type == "whatsapp_message"
            and not self.env.context.get("whatsapp_inbound")
        ):
            self._post_whatsapp_reaction(content, action)
        return res


class MailThreadWhatsApp(models.AbstractModel):
    _inherit = "mail.thread"

    def _store_thread_fields(self, res: Store.FieldList, *, request_list, **kwargs):
        super()._store_thread_fields(res, request_list=request_list, **kwargs)
        can_send = self.env["whatsapp.template"]._can_use_whatsapp(self._name)
        res.attr("canSendWhatsapp", value=lambda _r: can_send)


class ResPartnerWhatsApp(models.Model):
    _inherit = "res.partner"

    wa_channel_count = fields.Integer(
        string="WhatsApp",
        compute="_calc_wa_channel_count",
    )

    def _calc_wa_channel_count(self):
        Channel = self.env["discuss.channel"]
        for partner in self:
            partner.wa_channel_count = Channel.search_count(
                [("channel_type", "=", "whatsapp"), ("whatsapp_partner_id", "=", partner.id)]
            )

    def action_open_partner_wa_channels(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("WhatsApp Chats"),
            "res_model": "discuss.channel",
            "view_mode": "list,form",
            "views": [
                (self.env.ref("whatsapp.complete_whatsapp_discuss_channel_list").id, "list"),
                (False, "form"),
            ],
            "domain": [("channel_type", "=", "whatsapp"), ("whatsapp_partner_id", "=", self.id)],
        }

    @api.model
    def _find_or_create_from_number(self, number, name=False):
        e164 = format_wa_phone(number, force_format="E164") or str(number)
        digits = format_wa_phone(number, force_format="WHATSAPP") or "".join(
            c for c in str(number) if c.isdigit()
        )
        partner = self.sudo().search(
            [
                "|",
                ("phone", "ilike", digits[-8:] if len(digits) >= 8 else digits),
                ("phone", "=", e164),
            ],
            limit=1,
        )
        if partner:
            return partner
        partner = self.sudo().create({"name": name or e164, "phone": e164})
        partner.message_post(
            body=Markup("<p>%s</p>")
            % escape(_("Contact automatically created from inbound WhatsApp chat.")),
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )
        return partner

    @api.model
    def _find_or_create_from_whatsapp_identifiers(self, number, name=False):
        return self._find_or_create_from_number(number, name=name)


class IrActionsServerWhatsApp(models.Model):
    _inherit = "ir.actions.server"

    state = fields.Selection(
        selection_add=[("whatsapp", "Send WhatsApp")],
        ondelete={"whatsapp": "cascade"},
    )
    wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="WhatsApp Template",
        domain="[('model_id', '=', model_id), ('status', '=', 'approved')]",
    )

    def _run_action_whatsapp_multi(self, eval_context=None):
        if not self.wa_template_id:
            return False
        records = eval_context.get("records") or eval_context.get("record")
        if not records:
            return False
        composer = (
            self.env["whatsapp.composer"]
            .with_context(active_model=records._name, active_ids=records.ids)
            .create(
                {
                    "res_model": records._name,
                    "res_ids": str(records.ids),
                    "wa_template_id": self.wa_template_id.id,
                    "batch_mode": len(records) > 1,
                }
            )
        )
        composer._send_whatsapp_template(force_send_by_cron=True)
        return False
