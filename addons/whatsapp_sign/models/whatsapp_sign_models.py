# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import html2plaintext

_logger = logging.getLogger(__name__)

_WA_CHANNEL = "whatsapp"
_REQ_TPL_REF = "whatsapp_sign.sign_request_whatsapp_template"
_DONE_TPL_REF = "whatsapp_sign.sign_request_completion_whatsapp_template"
_REFUSE_TPL_REF = "whatsapp_sign.sign_request_refusal_whatsapp_template"

_SUDO_ITEM_FIELDS = frozenset(
    {
        "sign_link",
        "document_link",
        "attachments_download_link",
        "sign_request_id.refuser_partner",
        "sign_request_id.refuser_partner.name",
    }
)
_SAFE_ITEM_FIELDS = _SUDO_ITEM_FIELDS | frozenset(
    {
        "display_name",
        "partner_id",
        "partner_id.name",
        "partner_id.phone",
        "reference",
        "sign_request_id.reference",
        "sign_request_id.subject",
        "sign_request_id.validity",
        "sign_request_id.create_uid.name",
        "sign_request_id.signers_name",
        "sign_request_id.raw_optional_message",
        "sign_request_id.refusal_reason",
    }
)


def _traverse_dotted_attr(record, dotted_path: str):
    current = record
    for segment in dotted_path.split("."):
        if not current or segment not in current._fields:
            return False
        current = current[segment]
        if isinstance(current, models.BaseModel):
            current = current[:1]
    return current


def _dispatch_items_via_whatsapp(env, items, template) -> bool:
    if (
        not items
        or not template
        or template.sudo().status != "approved"
        or not template.sudo().wa_account_id
    ):
        return False
    composer_model = env["whatsapp.composer"].sudo().with_context(wa_skip_template_guard=True)
    template_id = template.id
    for item in items.sudo():
        phone = item.partner_id.phone if item.partner_id else ""
        if not phone:
            continue
        composer = composer_model.create(
            {
                "res_model": "sign.request.item",
                "res_ids": json.dumps([item.id]),
                "wa_template_id": template_id,
                "phone": phone,
            }
        )
        composer._send_whatsapp_template(force_send_by_cron=False)
    return True


def _mask_phone_tail(raw_phone: str | bool) -> str:
    digits = "".join(ch for ch in str(raw_phone or "") if ch.isdigit())
    tail = digits[-4:] if len(digits) >= 4 else digits
    return f"******{tail}" if tail else "******"


class ResCompanyWhatsAppSign(models.Model):
    _inherit = "res.company"

    sign_whatsapp_enabled = fields.Boolean("Send Requests through WhatsApp", default=False)
    sign_send_request_wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="Request Template",
        domain="[('model', '=', 'sign.request.item')]",
        ondelete="set null",
    )
    request_completion_wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="Completion Template",
        domain="[('model', '=', 'sign.request.item')]",
        ondelete="set null",
    )
    request_refusal_wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="Refusal Template",
        domain="[('model', '=', 'sign.request.item')]",
        ondelete="set null",
    )

    def _check_if_whatsapp_sign_is_enabled(self, require_approved: bool = False) -> bool:
        self.ensure_one()
        comp_su = self.sudo()
        if not comp_su.sign_whatsapp_enabled:
            return False
        templates = (
            comp_su.sign_send_request_wa_template_id,
            comp_su.request_completion_wa_template_id,
            comp_su.request_refusal_wa_template_id,
        )
        if not all(tpl.exists() for tpl in templates):
            return False
        if not self.env.su:
            if not self.env["whatsapp.template"].has_access("read"):
                return False
            for tpl in templates:
                try:
                    tpl.with_env(self.env).check_access("read")
                except AccessError:
                    return False
        if require_approved:
            return all(tpl.status == "approved" for tpl in templates)
        return True


class ResConfigSettingsWhatsAppSign(models.TransientModel):
    _inherit = "res.config.settings"

    sign_whatsapp_enabled = fields.Boolean(
        "Send Requests through WhatsApp",
        related="company_id.sign_whatsapp_enabled",
        readonly=False,
    )
    sign_send_request_wa_template_id = fields.Many2one(
        "whatsapp.template",
        related="company_id.sign_send_request_wa_template_id",
        string="Request Template",
        readonly=False,
    )
    request_completion_wa_template_id = fields.Many2one(
        "whatsapp.template",
        related="company_id.request_completion_wa_template_id",
        string="Completion Template",
        readonly=False,
    )
    request_refusal_wa_template_id = fields.Many2one(
        "whatsapp.template",
        related="company_id.request_refusal_wa_template_id",
        string="Refusal Template",
        readonly=False,
    )

    @api.onchange("sign_whatsapp_enabled")
    def _onchange_sign_whatsapp_enabled(self) -> None:
        if self.sign_whatsapp_enabled is False:
            return
        defaults = (
            ("sign_send_request_wa_template_id", _REQ_TPL_REF),
            ("request_completion_wa_template_id", _DONE_TPL_REF),
            ("request_refusal_wa_template_id", _REFUSE_TPL_REF),
        )
        for field_name, xmlid in defaults:
            if not self[field_name]:
                tpl = self.env.ref(xmlid, raise_if_not_found=False)
                if tpl:
                    self[field_name] = tpl


class SignRequestWhatsApp(models.Model):
    _inherit = "sign.request"

    send_channel = fields.Selection(
        selection_add=[(_WA_CHANNEL, "WhatsApp")], ondelete={_WA_CHANNEL: "set default"}
    )
    signers_name = fields.Char(
        string="Signer Names",
        compute="_compute_signers_name",
    )
    refuser_partner = fields.Many2one(
        comodel_name="res.partner",
        string="Refused By",
        compute="_compute_refuser_partner",
    )
    refusal_reason = fields.Text(string="Refusal Reason")
    raw_optional_message = fields.Text(
        string="Plain Optional Message",
        compute="_compute_raw_optional_message",
    )

    @api.depends("request_item_ids.partner_id.name")
    def _compute_signers_name(self) -> None:
        for req in self:
            names = [
                item.partner_id.display_name for item in req.request_item_ids if item.partner_id
            ]
            req.signers_name = ", ".join(dict.fromkeys(names))

    @api.depends("sign_log_ids.action", "sign_log_ids.partner_id")
    def _compute_refuser_partner(self) -> None:
        for req in self:
            refusal_log = req.sudo().sign_log_ids.filtered(
                lambda entry: entry.action == "refuse" and entry.partner_id
            )[-1:]
            req.refuser_partner = refusal_log.partner_id if refusal_log else False

    @api.depends("message")
    def _compute_raw_optional_message(self) -> None:
        for req in self:
            req.raw_optional_message = html2plaintext(req.message or "").strip()

    @api.constrains("send_channel", "communication_company_id")
    def _check_send_channel(self) -> None:
        for req in self:
            if req.send_channel != _WA_CHANNEL:
                continue
            company = req.communication_company_id or self.env.company
            if not company.sudo()._check_if_whatsapp_sign_is_enabled(require_approved=False):
                raise ValidationError(
                    self.env._(
                        "Enable WhatsApp signature delivery and assign Request, Completion, "
                        "and Refusal templates in Sign Settings before sending via WhatsApp."
                    )
                )

    def _format_masked_signer_phone(self, signer_item) -> str:
        raw = (
            signer_item.partner_id.phone if signer_item.partner_id else ""
        ) or signer_item.sms_number
        return _mask_phone_tail(raw)

    def _refuse(self, refuser_partner, refusal_reason=""):
        self.sudo().write({"refusal_reason": refusal_reason or ""})
        return super()._refuse(refuser_partner, refusal_reason=refusal_reason)

    def _send_completed_document(self):
        self.ensure_one()
        if self.send_channel == _WA_CHANNEL:
            company = self.communication_company_id or self.env.company
            if company.sudo()._check_if_whatsapp_sign_is_enabled(require_approved=True):
                dispatched = _dispatch_items_via_whatsapp(
                    self.env,
                    self.request_item_ids,
                    company.sudo().request_completion_wa_template_id,
                )
                if dispatched:
                    return True
            _logger.info(
                "WhatsApp completion template unavailable for sign.request %s; "
                "falling back to email.",
                self.id,
            )
        return super()._send_completed_document()

    def _send_refusal_notification(self, refuser_partner, refusal_reason=""):
        self.ensure_one()
        if self.send_channel == _WA_CHANNEL:
            company = self.communication_company_id or self.env.company
            if company.sudo()._check_if_whatsapp_sign_is_enabled(require_approved=True):
                dispatched = _dispatch_items_via_whatsapp(
                    self.env,
                    self.request_item_ids,
                    company.sudo().request_refusal_wa_template_id,
                )
                if dispatched:
                    return True
            _logger.info(
                "WhatsApp refusal template unavailable for sign.request %s; falling back to email.",
                self.id,
            )
        return super()._send_refusal_notification(refuser_partner, refusal_reason=refusal_reason)


_SIGN_ITEM_MODEL = "sign.request.item"
_SIGN_SEND_MODEL = "sign.send.request"


class SignRequestItemWhatsApp(models.Model):
    _inherit = _SIGN_ITEM_MODEL

    sign_link = fields.Char(string="WhatsApp Signing Link", groups="base.group_system", copy=False)
    document_link = fields.Char(
        string="Document Link",
        compute="_compute_whatsapp_links",
        groups="base.group_system",
    )
    attachments_download_link = fields.Char(
        string="Attachments Download Link",
        compute="_compute_whatsapp_links",
        groups="base.group_system",
    )

    @api.depends("access_token", "sign_request_id.access_token", "sign_request_id.attachment_ids")
    def _compute_whatsapp_links(self):
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "").rstrip("/")
        for item in self:
            req = item.sign_request_id.sudo()
            if req:
                item.document_link = f"{base_url}/sign/document/{req.id}/{req.access_token}"
                if req.attachment_ids:
                    item.attachments_download_link = (
                        f"{base_url}/sign/download/attachments/{req.id}/{item.sudo().access_token}"
                    )
                else:
                    item.attachments_download_link = ""
            else:
                item.document_link = ""
                item.attachments_download_link = ""

    @api.model
    def _wa_get_safe_phone_fields(self) -> list[str]:
        return ["partner_id.phone"]

    @api.model
    def _get_sudo_access_fields(self) -> set[str]:
        return set(_SUDO_ITEM_FIELDS)

    @api.model
    def _get_whatsapp_safe_fields(self) -> set[str]:
        return set(_SAFE_ITEM_FIELDS)

    def _check_partner_id(self):
        missing = [
            item.partner_id.display_name if item.partner_id else self.env._("Unassigned signer")
            for item in self
            if not item.partner_id or not (item.partner_id.phone or "").strip()
        ]
        if missing:
            raise UserError(
                self.env._(
                    "Each signer needs a phone number to receive a WhatsApp signature request: %s.",
                    ", ".join(dict.fromkeys(missing)),
                )
            )

    def message_post(self, **kwargs):
        self.ensure_one()
        return self.sign_request_id.message_post(**kwargs)

    def _refresh_expiring_sign_link(self) -> str:
        self.ensure_one()
        item_su = self.sudo()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "").rstrip("/")
        ts = item_su._generate_expiry_link_timestamp()
        sig = item_su._generate_expiry_signature(item_su.sign_request_id.id, ts)
        url = (
            f"{base_url}/sign/document/mail/{item_su.sign_request_id.id}/{item_su.access_token}"
            f"?timestamp={ts}&exp={sig}"
        )
        item_su.write({"sign_link": url})
        return url

    def send_signature_accesses(self, user_id=None, force_send=True):
        wa_items = self.sudo().filtered(lambda ri: ri.sign_request_id.send_channel == _WA_CHANNEL)
        regular_items = self.browse(set(self.ids) - set(wa_items.ids))
        if regular_items:
            super(SignRequestItemWhatsApp, regular_items).send_signature_accesses(
                user_id=user_id, force_send=force_send
            )
        for item in wa_items:
            if item.state != "sent":
                continue
            company = item.sign_request_id.communication_company_id or self.env.company
            if not company._check_if_whatsapp_sign_is_enabled(require_approved=True):
                super(SignRequestItemWhatsApp, item).send_signature_accesses(
                    user_id=user_id, force_send=force_send
                )
                continue
            item._check_partner_id()
            item._refresh_expiring_sign_link()
            sent = _dispatch_items_via_whatsapp(
                self.env, item, company.sign_send_request_wa_template_id
            )
            if sent:
                item.write({"is_mail_sent": True})
            else:
                super(SignRequestItemWhatsApp, item).send_signature_accesses(
                    user_id=user_id, force_send=force_send
                )
        return True


class WhatsAppTemplateSignVariable(models.Model):
    _inherit = "whatsapp.template"

    def _resolve_variable_value(self, var, record=None, free_text_map=None, demo_fallback=False):
        if (
            record is not None
            and record._name == "sign.request.item"
            and var.field_type == "field"
            and var.field_name
            and var.field_name in record._get_sudo_access_fields()
        ):
            return super()._resolve_variable_value(
                var, record=record.sudo(), free_text_map=free_text_map, demo_fallback=demo_fallback
            )
        return super()._resolve_variable_value(
            var, record=record, free_text_map=free_text_map, demo_fallback=demo_fallback
        )


class WhatsAppTemplateVariableSignAccess(models.Model):
    _inherit = "whatsapp.template.variable"

    def _read_protected_field_value(self, record):
        self.ensure_one()
        if not record or self.field_type != "field" or not self.field_name:
            return ""
        target = record
        if (
            record._name == "sign.request.item"
            and self.field_name in record._get_sudo_access_fields()
        ):
            target = record.sudo()
        val = _traverse_dotted_attr(target, self.field_name)
        if isinstance(val, models.BaseModel):
            return val.display_name or ""
        return str(val) if val not in (False, None) else ""


class WhatsAppComposerDottedPhone(models.TransientModel):
    _inherit = "whatsapp.composer"

    def _extract_record_phone(self, record):
        phone_path = self.wa_template_id.phone_field if self.wa_template_id else ""
        if phone_path and "." in phone_path and record:
            resolved = _traverse_dotted_attr(record.sudo(), phone_path)
            if resolved and not isinstance(resolved, models.BaseModel):
                return str(resolved)
        return super()._extract_record_phone(record)


class SignSendRequestWhatsApp(models.TransientModel):
    _inherit = _SIGN_SEND_MODEL

    is_whatsapp_feature_enabled = fields.Boolean(
        string="WhatsApp Signing Ready",
        compute="_compute_is_whatsapp_feature_enabled",
    )

    @api.depends_context("company", "allowed_company_ids", "uid")
    def _compute_is_whatsapp_feature_enabled(self) -> None:
        enabled = self.env.company._check_if_whatsapp_sign_is_enabled(require_approved=True)
        for wiz in self:
            wiz.is_whatsapp_feature_enabled = enabled

    def _collect_wizard_signers(self):
        self.ensure_one()
        if self.signer_ids:
            missing_roles = [ln.role_id.name for ln in self.signer_ids if not ln.partner_id]
            if missing_roles:
                raise ValidationError(
                    self.env._("Choose a contact for signer role(s): %s.", ", ".join(missing_roles))
                )
            return self.signer_ids.mapped("partner_id")
        if not self.signer_id:
            raise ValidationError(self.env._("Select at least one signer contact."))
        return self.signer_id

    def _check_whatsapp_requirements(self) -> None:
        self.ensure_one()
        if not self.env.company._check_if_whatsapp_sign_is_enabled(require_approved=True):
            raise ValidationError(
                self.env._(
                    "WhatsApp signature delivery is not enabled with approved templates for %s.",
                    self.env.company.display_name,
                )
            )
        partners = self._collect_wizard_signers()
        without_phone = [p.display_name for p in partners if not (p.phone or "").strip()]
        if without_phone:
            raise UserError(
                self.env._(
                    "Add a phone number before sending via WhatsApp for: %s.",
                    ", ".join(dict.fromkeys(without_phone)),
                )
            )

    def _validate_before_create(self):
        if self.env.context.get("sign_via_whatsapp"):
            self.ensure_one()
            if not self.template_id:
                raise UserError(self.env._("Select a PDF template before sending."))
            today = fields.Date.context_today(self)
            if self.validity and self.validity < today:
                raise ValidationError(self.env._("The Valid Until date cannot be in the past."))
            if self.reminder_enabled and (self.reminder <= 0 or self.reminder > 365):
                raise ValidationError(
                    self.env._("Reminder interval must be between 1 and 365 days.")
                )
            target = self.sudo(False) if not self.env.su else self
            target._check_whatsapp_requirements()
            return
        return super()._validate_before_create()

    def create_request(self, send_mail=True):
        if self.env.context.get("sign_via_whatsapp"):
            return super(
                SignSendRequestWhatsApp,
                self.with_context(default_send_channel=_WA_CHANNEL),
            ).create_request(send_mail=send_mail)
        return super().create_request(send_mail=send_mail)

    def send_via_whatsapp(self):
        self.ensure_one()
        req = self.with_context(sign_via_whatsapp=True).create_request(
            send_mail=not bool(self.scheduled_date)
        )
        return req.go_to_document()
