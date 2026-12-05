# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import ast
import base64
import json

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError

from ..tools.whatsapp_utils import format_wa_phone


class WhatsAppComposer(models.TransientModel):
    _name = "whatsapp.composer"
    _description = "Send WhatsApp Message"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        res_model = res.get("res_model") or ctx.get("default_res_model") or ctx.get("active_model")
        active_ids = ctx.get("active_ids") or ([ctx["active_id"]] if ctx.get("active_id") else [])
        if res_model:
            res["res_model"] = res_model
        if active_ids and not res.get("res_ids"):
            res["res_ids"] = json.dumps(active_ids)
        if len(active_ids) > 1:
            res["batch_mode"] = True

        # Ensure an approved template exists for res_model when launched interactively
        if res_model and not res.get("wa_template_id") and not ctx.get("wa_skip_template_guard"):
            default_tpl = self.env["whatsapp.template"]._find_default_for_model(res_model)
            if not default_tpl:
                if self.env.user.has_group("whatsapp.group_whatsapp_admin"):
                    action = self.env["ir.actions.actions"]._for_xml_id(
                        "whatsapp.action_whatsapp_template"
                    )
                    action["domain"] = [("model", "=", res_model)]
                    raise RedirectWarning(
                        _(
                            "No approved WhatsApp Template exists for this model yet. "
                            "Create and approve a template first."
                        ),
                        action,
                        _("Configure Templates"),
                    )
                raise ValidationError(
                    _("No approved WhatsApp Template is available for this model.")
                )
            res["wa_template_id"] = default_tpl.id
        return res

    res_model = fields.Char(string="Document Model", required=True)
    res_ids = fields.Char(string="Document IDs", required=True)
    batch_mode = fields.Boolean(string="Is Batch Mode", default=False)
    attachment_id = fields.Many2one("ir.attachment", string="Attachment")
    wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="Template",
        domain="[('model', '=', res_model), ('status', '=', 'approved'), ('quality', '!=', 'red')]",
    )
    phone = fields.Char(string="Phone", compute="_calc_phone", store=True, readonly=False)
    preview_whatsapp = fields.Html(
        string="Message Preview",
        compute="_calc_preview_whatsapp",
        sanitize=False,
    )
    blocklisted_phone_number_count = fields.Integer(compute="_calc_phone_validation_counts")
    invalid_phone_number_count = fields.Integer(compute="_calc_phone_validation_counts")
    is_header_free_text = fields.Boolean(compute="_calc_free_text_meta")
    number_of_free_text = fields.Integer(compute="_calc_free_text_meta")
    is_button_dynamic = fields.Boolean(compute="_calc_free_text_meta")
    number_of_free_text_button = fields.Integer(compute="_calc_free_text_meta")

    header_text_1 = fields.Char(string="Header Free Text", trim=True)
    header_text_1_placeholder = fields.Char(compute="_calc_free_text_meta")

    free_text_1 = fields.Char(string="Free Text 1", trim=True)
    free_text_1_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_2 = fields.Char(string="Free Text 2", trim=True)
    free_text_2_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_3 = fields.Char(string="Free Text 3", trim=True)
    free_text_3_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_4 = fields.Char(string="Free Text 4", trim=True)
    free_text_4_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_5 = fields.Char(string="Free Text 5", trim=True)
    free_text_5_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_6 = fields.Char(string="Free Text 6", trim=True)
    free_text_6_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_7 = fields.Char(string="Free Text 7", trim=True)
    free_text_7_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_8 = fields.Char(string="Free Text 8", trim=True)
    free_text_8_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_9 = fields.Char(string="Free Text 9", trim=True)
    free_text_9_placeholder = fields.Char(compute="_calc_free_text_meta")
    free_text_10 = fields.Char(string="Free Text 10", trim=True)
    free_text_10_placeholder = fields.Char(compute="_calc_free_text_meta")

    button_dynamic_url_1 = fields.Char(string="Button Url 1", trim=True)
    button_dynamic_url_1_placeholder = fields.Char(compute="_calc_free_text_meta")
    button_dynamic_url_2 = fields.Char(string="Button Url 2", trim=True)
    button_dynamic_url_2_placeholder = fields.Char(compute="_calc_free_text_meta")

    def _get_active_records(self):
        self.ensure_one()
        if not self.res_model or self.res_model not in self.env:
            return self.env["res.partner"].browse()
        raw = self.res_ids or "[]"
        try:
            ids = ast.literal_eval(raw) if isinstance(raw, str) else list(raw)
        except Exception:
            ids = []
        if isinstance(ids, int):
            ids = [ids]
        return self.env[self.res_model].browse(ids).exists()

    def _extract_record_phone(self, record):
        fname = self.wa_template_id.phone_field if self.wa_template_id else False
        if fname and fname in record._fields and record[fname]:
            return str(record[fname])
        for cand in ("phone", "mobile", "whatsapp_number", "work_phone"):
            if cand in record._fields and record[cand]:
                return str(record[cand])
        return ""

    @api.depends("res_model", "res_ids", "wa_template_id")
    def _calc_phone(self):
        for comp in self:
            if comp.batch_mode:
                comp.phone = False
                continue
            if self.env.context.get("default_phone"):
                comp.phone = self.env.context["default_phone"]
                continue
            recs = comp._get_active_records()
            comp.phone = comp._extract_record_phone(recs[:1]) if recs else ""

    @api.depends("wa_template_id", "wa_template_id.variable_ids")
    def _calc_free_text_meta(self):
        for comp in self:
            tpl = comp.wa_template_id
            h_vars = tpl.variable_ids.filtered(
                lambda v: v.line_type == "header" and v.field_type == "free_text"
            )
            b_vars = tpl.variable_ids.filtered(
                lambda v: v.line_type == "body" and v.field_type == "free_text"
            )
            btn_vars = tpl.variable_ids.filtered(
                lambda v: v.line_type == "button" and v.field_type == "free_text"
            )
            comp.is_header_free_text = bool(h_vars)
            comp.header_text_1_placeholder = h_vars[:1].demo_value or "" if h_vars else ""
            comp.number_of_free_text = min(len(b_vars), 10)
            for idx in range(1, 11):
                val = b_vars[idx - 1].demo_value if idx <= len(b_vars) else ""
                comp[f"free_text_{idx}_placeholder"] = val or ""
            comp.is_button_dynamic = bool(btn_vars)
            comp.number_of_free_text_button = min(len(btn_vars), 2)
            for idx in range(1, 3):
                val = btn_vars[idx - 1].demo_value if idx <= len(btn_vars) else ""
                comp[f"button_dynamic_url_{idx}_placeholder"] = val or ""

    @api.depends("res_model", "res_ids", "phone", "wa_template_id", "batch_mode")
    def _calc_phone_validation_counts(self):
        Msg = self.env["whatsapp.message"]
        for comp in self:
            account = comp.wa_template_id.wa_account_id if comp.wa_template_id else False
            blocked = 0
            invalid = 0
            if comp.batch_mode:
                for rec in comp._get_active_records():
                    raw_num = comp._extract_record_phone(rec)
                    if not format_wa_phone(raw_num, force_format="WHATSAPP"):
                        invalid += 1
                    elif Msg._is_phone_blacklisted_or_blocked(raw_num, account):
                        blocked += 1
            else:
                raw_num = comp.phone or ""
                if not format_wa_phone(raw_num, force_format="WHATSAPP"):
                    invalid = 1
                elif Msg._is_phone_blacklisted_or_blocked(raw_num, account):
                    blocked = 1
            comp.blocklisted_phone_number_count = blocked
            comp.invalid_phone_number_count = invalid

    def _collect_free_text_map(self):
        self.ensure_one()
        tpl = self.wa_template_id
        if not tpl:
            return {}
        mapping = {}
        h_vars = tpl.variable_ids.filtered(
            lambda v: v.line_type == "header" and v.field_type == "free_text"
        )
        if h_vars and self.header_text_1:
            mapping[h_vars[0].id] = self.header_text_1
            mapping[f"header:{h_vars[0].name}"] = self.header_text_1
        b_vars = tpl.variable_ids.filtered(
            lambda v: v.line_type == "body" and v.field_type == "free_text"
        )
        for idx, var in enumerate(b_vars[:10], start=1):
            val = self[f"free_text_{idx}"]
            if val:
                mapping[var.id] = val
                mapping[f"body:{var.name}"] = val
        btn_vars = tpl.variable_ids.filtered(
            lambda v: v.line_type == "button" and v.field_type == "free_text"
        )
        for idx, var in enumerate(btn_vars[:2], start=1):
            val = self[f"button_dynamic_url_{idx}"]
            if val:
                mapping[var.id] = val
                mapping[f"button:{var.name}"] = val
        return mapping

    def _get_html_preview_whatsapp(self, rec=None):
        self.ensure_one()
        if not self.wa_template_id:
            return ""
        target = rec or self._get_active_records()[:1]
        ctx = self.wa_template_id._get_preview_context(
            record=target,
            free_text_map=self._collect_free_text_map(),
            demo_fallback=True,
        )
        return self.env["ir.qweb"]._render("whatsapp.template_message_preview", ctx)

    @api.depends(
        "wa_template_id",
        "header_text_1",
        "free_text_1",
        "free_text_2",
        "free_text_3",
        "free_text_4",
        "free_text_5",
        "free_text_6",
        "free_text_7",
        "free_text_8",
        "free_text_9",
        "free_text_10",
        "button_dynamic_url_1",
        "button_dynamic_url_2",
    )
    def _calc_preview_whatsapp(self):
        for comp in self:
            comp.preview_whatsapp = comp._get_html_preview_whatsapp()

    def _create_whatsapp_messages_values(self):
        self.ensure_one()
        tpl = self.wa_template_id
        if not tpl:
            raise UserError(_("Please choose a WhatsApp template."))
        if not tpl.wa_account_id:
            raise UserError(
                _("The selected template is not linked to a WhatsApp Business Account.")
            )
        # Check User Phone variable requirement
        if tpl.variable_ids.filtered(lambda v: v.field_type == "user_phone"):
            user_phone = self.env.user.phone or (
                self.env.user.partner_id.phone if self.env.user.partner_id else ""
            )
            if not user_phone:
                raise ValidationError(
                    _("Your user profile requires a phone number to send this template.")
                )

        records = self._get_active_records()
        free_map = self._collect_free_text_map()
        Msg = self.env["whatsapp.message"]
        created_msgs = Msg.browse()
        seen_payloads = set()

        for rec in records:
            raw_phone = (
                self._extract_record_phone(rec)
                if self.batch_mode
                else (self.phone or self._extract_record_phone(rec))
            )
            formatted_wa = format_wa_phone(raw_phone, force_format="WHATSAPP")
            is_blocked = Msg._is_phone_blacklisted_or_blocked(raw_phone, tpl.wa_account_id)

            body_html = tpl._get_formatted_body(
                demo_fallback=True, variable_values=free_map, record=rec
            )
            header_text = tpl._get_formatted_header(
                demo_fallback=True, variable_values=free_map, record=rec
            )
            full_html = (
                f"<p><strong>{header_text}</strong></p>{body_html}"
                if header_text
                else str(body_html)
            )
            attachments = []
            if self.attachment_id:
                attachments.append(self.attachment_id.id)
            elif tpl.header_type == "document" and tpl.report_id:
                pdf_content, _fmt = tpl.report_id._render_qweb_pdf(
                    tpl.report_id.report_name, [rec.id]
                )
                att = self.env["ir.attachment"].create(
                    {
                        "name": f"{tpl.template_name}_{rec.id}.pdf",
                        "datas": base64.b64encode(pdf_content),
                        "mimetype": "application/pdf",
                        "res_model": rec._name,
                        "res_id": rec.id,
                    }
                )
                attachments.append(att.id)
            elif tpl.header_attachment_id:
                attachments.append(tpl.header_attachment_id.id)

            mail_msg = rec.with_context(
                whatsapp_template_send=True,
                whatsapp_skip_outbound_create=True,
                mail_create_nosubscribe=True,
            ).message_post(
                body=full_html,
                message_type="whatsapp_message",
                subtype_xmlid="mail.mt_comment",
                attachment_ids=attachments,
            )

            state = "outgoing"
            failure_type = False
            failure_reason = False
            if not formatted_wa:
                state = "error"
                failure_type = "phone_invalid"
                failure_reason = _("Invalid or missing recipient phone number.")
            elif is_blocked:
                state = "error"
                failure_type = "blacklisted"
                failure_reason = _("Recipient number is blacklisted or blocked.")
            elif self.batch_mode and not (tpl.header_type == "document" and tpl.report_id):
                dedup_key = (formatted_wa, full_html)
                if dedup_key in seen_payloads:
                    state = "cancel"
                    failure_reason = _("Duplicate message skipped during batch send.")
                else:
                    seen_payloads.add(dedup_key)

            wa_msg = Msg.create(
                {
                    "mobile_number": raw_phone or "",
                    "mobile_number_formatted": formatted_wa or "",
                    "message_type": "outbound",
                    "state": state,
                    "failure_type": failure_type,
                    "failure_reason": failure_reason,
                    "free_text_json": {str(k): v for k, v in free_map.items()},
                    "wa_template_id": tpl.id,
                    "wa_account_id": tpl.wa_account_id.id,
                    "mail_message_id": mail_msg.id,
                }
            )
            created_msgs |= wa_msg
        return created_msgs

    def _send_whatsapp_template(self, force_send_by_cron=False):
        messages = self._create_whatsapp_messages_values()
        outgoing = messages.filtered(lambda m: m.state == "outgoing")
        if outgoing:
            outgoing._send(force_send_by_cron=force_send_by_cron or self.batch_mode)
        return messages

    def action_send_whatsapp_template(self):
        self._send_whatsapp_template()
        return {"type": "ir.actions.act_window_close"}


class WhatsAppInteractiveComposer(models.TransientModel):
    _name = "whatsapp.interactive.composer"
    _description = "Send Interactive WhatsApp Message"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not self.env["whatsapp.interactive"].search_count([]):
            if self.env.user.has_group("whatsapp.group_whatsapp_admin"):
                action = self.env["ir.actions.actions"]._for_xml_id(
                    "whatsapp.action_whatsapp_interactive"
                )
                raise RedirectWarning(
                    _("No WhatsApp Interactive Templates are configured yet."),
                    action,
                    _("Configure Interactive Templates"),
                )
            raise ValidationError(_("No WhatsApp Interactive Templates are available."))
        if not res.get("wa_interactive_id"):
            first = self.env["whatsapp.interactive"].search([], limit=1)
            if first:
                res["wa_interactive_id"] = first.id
        return res

    discuss_channel_id = fields.Many2one("discuss.channel", string="Channel", required=True)
    wa_interactive_id = fields.Many2one(
        "whatsapp.interactive",
        string="Interactive Template",
        required=True,
    )
    preview_whatsapp = fields.Html(
        string="Preview",
        compute="_calc_preview",
        sanitize=False,
    )

    @api.depends("wa_interactive_id")
    def _calc_preview(self):
        for comp in self:
            if comp.wa_interactive_id:
                ctx = comp.wa_interactive_id._get_preview_values()
                comp.preview_whatsapp = self.env["ir.qweb"]._render(
                    "whatsapp.template_message_preview", ctx
                )
            else:
                comp.preview_whatsapp = ""

    def action_send_whatsapp_interactive(self):
        self.ensure_one()
        channel = self.discuss_channel_id
        if channel.channel_type != "whatsapp":
            raise UserError(_("Interactive templates can only be sent in WhatsApp channels."))
        if channel.whatsapp_channel_blocked:
            raise UserError(_("Cannot send an interactive message to a blocked contact."))
        if not channel.whatsapp_channel_active:
            raise UserError(
                _(
                    "Interactive messages can only be sent within the 24-hour "
                    "customer service window."
                )
            )
        inter = self.wa_interactive_id
        att_ids = []
        if inter.header_attachment_id:
            att_copy = inter.header_attachment_id.sudo().copy(
                {"res_model": "discuss.channel", "res_id": channel.id}
            )
            att_ids.append(att_copy.id)
        mail_msg = channel.with_context(
            whatsapp_skip_outbound_create=True,
            mail_create_nosubscribe=True,
        ).message_post(
            body=inter._get_formatted_body(),
            message_type="whatsapp_message",
            subtype_xmlid="mail.mt_comment",
            attachment_ids=att_ids,
        )
        channel._create_outbound_wa_message(mail_msg, wa_interactive=inter)
        return {"type": "ir.actions.act_window_close"}


class WhatsAppPreview(models.TransientModel):
    _name = "whatsapp.preview"
    _description = "WhatsApp Preview"

    wa_template_id = fields.Many2one("whatsapp.template", string="Template")
    wa_interactive_id = fields.Many2one("whatsapp.interactive", string="Interactive Template")
    preview_whatsapp = fields.Html(
        string="Preview",
        compute="_calc_preview",
        sanitize=False,
    )

    @api.depends("wa_template_id", "wa_interactive_id")
    def _calc_preview(self):
        for rec in self:
            if rec.wa_template_id:
                ctx = rec.wa_template_id._get_preview_context(demo_fallback=True)
                rec.preview_whatsapp = self.env["ir.qweb"]._render(
                    "whatsapp.template_message_preview", ctx
                )
            elif rec.wa_interactive_id:
                ctx = rec.wa_interactive_id._get_preview_values()
                rec.preview_whatsapp = self.env["ir.qweb"]._render(
                    "whatsapp.template_message_preview", ctx
                )
            else:
                rec.preview_whatsapp = ""
