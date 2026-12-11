# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class SignSendRequest(models.TransientModel):
    _name = "sign.send.request"
    _description = "Send Signature Request Wizard"

    template_id = fields.Many2one(
        "sign.template",
        string="Template",
        default=lambda self: self._default_template_id(),
    )
    available_template_ids = fields.Many2many(
        "sign.template",
        compute="_compute_available_template_ids",
    )
    has_default_template = fields.Boolean(
        default=lambda self: bool(self._default_template_id()),
    )
    reference_doc = fields.Char(string="Linked Record")
    activity_id = fields.Many2one("mail.activity", string="Activity")
    signer_ids = fields.One2many(
        "sign.send.request.signer",
        "sign_send_request_id",
        string="Signers",
    )
    set_sign_order = fields.Boolean(
        string="Signing Order",
        default=False,
        help="Send invitations sequentially according to each signer's step number.",
    )
    signing_order_mandatory = fields.Boolean(default=False)
    signer_id = fields.Many2one("res.partner", string="Contact")
    signers_count = fields.Integer(compute="_compute_signers_count")
    cc_partner_ids = fields.Many2many("res.partner", string="CC")
    is_user_signer = fields.Boolean(compute="_compute_is_user_signer")
    subject = fields.Char(string="Subject")
    body = fields.Html(string="Message")
    message_cc = fields.Html(string="CC Message")
    attachment_ids = fields.Many2many("ir.attachment", string="Attachments")
    filename = fields.Char(string="Filename")
    validity = fields.Date(
        string="Valid Until",
        required=True,
        default=lambda self: fields.Date.context_today(self) + timedelta(days=60),
        help="After this date the signature request expires automatically.",
    )
    reminder_enabled = fields.Boolean(string="Reminders", default=False)
    reminder = fields.Integer(string="Every (days)", default=7)
    certificate_reference = fields.Boolean(
        string="Hide certificate key on pages",
        default=False,
        help="When checked, the integrity hash key is omitted from the top margin of signed pages.",
    )
    scheduled_date = fields.Datetime(string="Scheduled Date")
    only_autofill_readonly = fields.Boolean(compute="_compute_quick_sign_flags")
    display_download_button = fields.Boolean(compute="_compute_quick_sign_flags")
    log_request_activity = fields.Boolean(default=False)
    activity_type_id = fields.Many2one("mail.activity.type", string="Activity Type")
    sign_directly_without_mail = fields.Boolean(
        default=lambda self: bool(self.env.context.get("sign_directly_without_mail")),
    )

    @api.model
    def _default_template_id(self):
        ctx_tpl = self.env.context.get("default_template_id")
        if ctx_tpl:
            return int(ctx_tpl)
        if self.env.context.get("active_model") == "sign.template" and self.env.context.get(
            "active_id"
        ):
            return int(self.env.context["active_id"])
        return False

    @api.depends("reference_doc")
    def _compute_available_template_ids(self):
        all_active = self.env["sign.template"].search([("active", "=", True)])
        for rec in self:
            if rec.reference_doc and "," in rec.reference_doc:
                mname = rec.reference_doc.split(",", 1)[0]
                rec.available_template_ids = all_active.filtered(
                    lambda t, mn=mname: not t.model_id or t.model_id.model == mn
                )
            else:
                rec.available_template_ids = all_active

    @api.depends("signer_ids")
    def _compute_signers_count(self):
        for rec in self:
            rec.signers_count = len(rec.signer_ids)

    @api.depends("signer_ids.partner_id", "signer_id")
    def _compute_is_user_signer(self):
        me = self.env.user.partner_id
        for rec in self:
            partners = rec.signer_ids.mapped("partner_id") | rec.signer_id
            rec.is_user_signer = me in partners

    @api.depends("template_id", "signer_ids", "signer_ids.partner_id", "signer_id")
    def _compute_quick_sign_flags(self):
        me_user = self.env.user
        me_partner = me_user.partner_id
        for rec in self:
            tpl = rec.template_id
            if not tpl:
                rec.only_autofill_readonly = False
                rec.display_download_button = False
                continue
            partners = rec.signer_ids.mapped("partner_id") or rec.signer_id
            single_me = len(partners) == 1 and partners == me_partner
            items = tpl.sign_item_ids
            has_sig = any(i.type_id.item_type == "signature" for i in items)
            has_init = any(i.type_id.item_type == "initial" for i in items)
            all_auto = all(
                i.constant
                or i.type_id.item_type in ("date", "stamp", "signature", "initial")
                or bool(i.type_id.sudo().auto_field)
                for i in items
            )
            has_stored_sig = (not has_sig or bool(me_user.sudo().sign_signature_data)) and (
                not has_init or bool(me_user.sudo().sign_initials_data)
            )
            rec.only_autofill_readonly = all_auto
            rec.display_download_button = bool(single_me and all_auto and has_stored_sig and items)

    @api.model
    def _get_default_signer(self, role=None, reference_doc=None):
        """Extension hook allowing record-specific bridges to suggest a default signer partner."""
        return False

    @api.onchange("template_id")
    def _onchange_template_id(self):
        tpl = self.template_id
        if not tpl:
            self.signer_ids = [(5, 0, 0)]
            return
        self.filename = tpl.name
        self.subject = _("Signature Request - %s", tpl.name)
        self.body = tpl.message or ""
        self.cc_partner_ids = [(6, 0, tpl.cc_partner_ids.ids)]
        days = tpl.signature_request_validity or 60
        self.validity = fields.Date.context_today(self) + timedelta(days=days)
        roles = tpl.sign_item_role_ids.sorted(key=lambda r: (r.sequence, r.id))
        lines = []
        for idx, role in enumerate(roles, start=1):
            partner = (
                role.assign_to
                or (self.env.user.partner_id if self.sign_directly_without_mail else False)
                or self._get_default_signer(role=role, reference_doc=self.reference_doc)
            )
            lines.append(
                (
                    0,
                    0,
                    {
                        "role_id": role.id,
                        "partner_id": partner.id if partner else False,
                        "mail_sent_order": idx,
                    },
                )
            )
        self.signer_ids = [(5, 0, 0)] + lines
        if not roles:
            fallback = (
                self.env.user.partner_id
                if self.sign_directly_without_mail
                else self._get_default_signer(reference_doc=self.reference_doc)
            )
            if fallback:
                self.signer_id = fallback

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        tpl_id = res.get("template_id") or self._default_template_id()
        ref_doc = res.get("reference_doc") or self.env.context.get("default_reference_doc")
        if tpl_id:
            tpl = self.env["sign.template"].browse(int(tpl_id)).exists()
            if tpl:
                res["template_id"] = tpl.id
                res["has_default_template"] = True
                res["filename"] = tpl.name
                res["subject"] = _("Signature Request - %s", tpl.name)
                res["body"] = tpl.message or ""
                res["cc_partner_ids"] = [(6, 0, tpl.cc_partner_ids.ids)]
                res["validity"] = fields.Date.context_today(self) + timedelta(
                    days=tpl.signature_request_validity or 60
                )
                roles = tpl.sign_item_role_ids.sorted(key=lambda r: (r.sequence, r.id))
                sign_now = bool(self.env.context.get("sign_directly_without_mail"))
                lines = []
                for idx, role in enumerate(roles, start=1):
                    partner = (
                        role.assign_to
                        or (self.env.user.partner_id if sign_now else False)
                        or self._get_default_signer(role=role, reference_doc=ref_doc)
                    )
                    lines.append(
                        (
                            0,
                            0,
                            {
                                "role_id": role.id,
                                "partner_id": partner.id if partner else False,
                                "mail_sent_order": idx,
                            },
                        )
                    )
                res["signer_ids"] = lines
                if not roles:
                    fallback = (
                        self.env.user.partner_id
                        if sign_now
                        else self._get_default_signer(reference_doc=ref_doc)
                    )
                    if fallback:
                        res["signer_id"] = fallback.id
        elif "signer_id" in fields_list and not res.get("signer_id") and ref_doc:
            fallback = self._get_default_signer(reference_doc=ref_doc)
            if fallback:
                res["signer_id"] = fallback.id
        return res

    def _validate_before_create(self):
        self.ensure_one()
        if not self.template_id:
            raise UserError(_("Please select or upload a PDF template first."))
        if not self.env.user.email:
            raise ValidationError(
                _("Your user account requires an email address before sending signature requests.")
            )
        today = fields.Date.context_today(self)
        if self.validity and self.validity < today:
            raise ValidationError(_("The Valid Until date cannot be set in the past."))
        if self.reminder_enabled and (self.reminder <= 0 or self.reminder > 365):
            raise ValidationError(_("Reminder interval must be between 1 and 365 days."))
        alias_model = self.env["mail.alias"].sudo()
        signers = self.signer_ids
        if signers:
            for ln in signers:
                if not ln.partner_id:
                    raise ValidationError(
                        _("Select a contact for signer role '%s'.", ln.role_id.name)
                    )
                if not ln.partner_id.email:
                    raise ValidationError(
                        _("Signer '%s' must have a valid email address.", ln.partner_id.name)
                    )
                local_part = ln.partner_id.email.split("@", 1)[0].strip().lower()
                if local_part and alias_model.search_count([("alias_name", "=", local_part)]):
                    raise ValidationError(
                        _(
                            "Email '%s' matches an internal mail alias and cannot be"
                            " used as a signer.",
                            ln.partner_id.email,
                        )
                    )
        elif not self.signer_id or not self.signer_id.email:
            raise ValidationError(_("Select at least one contact with a valid email address."))

    def create_request(self, send_mail=True):
        self.ensure_one()
        self._validate_before_create()
        tpl = self.template_id
        signer_cmds = []
        if self.signer_ids:
            for ln in self.signer_ids:
                order = ln.mail_sent_order if self.set_sign_order else 1
                signer_cmds.append(
                    (
                        0,
                        0,
                        {
                            "role_id": ln.role_id.id,
                            "partner_id": ln.partner_id.id,
                            "mail_sent_order": max(1, order),
                        },
                    )
                )
        else:
            default_role = self.env.ref(
                "sign.sign_item_role_default", raise_if_not_found=False
            ) or self.env["sign.item.role"].search([], limit=1)
            signer_cmds.append(
                (
                    0,
                    0,
                    {
                        "role_id": default_role.id,
                        "partner_id": self.signer_id.id,
                        "mail_sent_order": 1,
                    },
                )
            )

        req_vals = {
            "template_id": tpl.id,
            "reference": self.filename or tpl.name,
            "subject": self.subject or _("Signature Request - %s", tpl.name),
            "message": self.body,
            "message_cc": self.message_cc,
            "validity": self.validity,
            "reminder_enabled": self.reminder_enabled,
            "reminder": self.reminder or 7,
            "certificate_reference": self.certificate_reference,
            "scheduled_date": self.scheduled_date,
            "state": "scheduled" if self.scheduled_date else "sent",
            "template_tags": [(6, 0, tpl.tag_ids.ids)],
            "attachment_ids": [(6, 0, self.attachment_ids.ids)],
            "request_item_ids": signer_cmds,
        }
        if self.reference_doc and "," in self.reference_doc:
            req_vals["reference_doc"] = self.reference_doc

        req = self.env["sign.request"].with_context(no_sign_mail=not send_mail).create(req_vals)
        if self.cc_partner_ids:
            req.message_subscribe(partner_ids=self.cc_partner_ids.ids)
        if self.activity_id:
            self.activity_id.sudo().write({"sign_request_id": req.id})
        return req

    def send_request(self):
        self.ensure_one()
        req = self.create_request(send_mail=not bool(self.scheduled_date))
        return req.go_to_document()

    def sign_directly(self):
        self.ensure_one()
        req = self.create_request(send_mail=False)
        return req.go_to_signable_document()

    def quick_sign(self):
        """Auto-fill, sign, finalize, and download when current user is sole signer (R6)."""
        self.ensure_one()
        req = self.create_request(send_mail=False)
        ri = req.request_item_ids[:1]
        if not ri:
            return req.go_to_document()
        values = {}
        me = self.env.user.sudo()
        for item in req.template_id.sign_item_ids.filtered(
            lambda i: i.responsible_id == ri.role_id
        ):
            itype = item.type_id.item_type
            if itype == "signature" and me.sign_signature_data:
                values[str(item.id)] = "data:image/png;base64," + me.sign_signature_data.decode()
            elif itype == "initial" and me.sign_initials_data:
                values[str(item.id)] = "data:image/png;base64," + me.sign_initials_data.decode()
            else:
                values[str(item.id)] = ri._get_auto_field_value(item)
        ri._sign(values)
        return {
            "type": "ir.actions.client",
            "tag": "sign_download_document_and_return",
            "params": {
                "url": f"/sign/download/{req.id}/{req.sudo().access_token}/completed",
                "request_id": req.id,
            },
        }


class SignSendRequestSigner(models.TransientModel):
    _name = "sign.send.request.signer"
    _description = "Signature Request Wizard Signer Line"
    _order = "mail_sent_order asc, id asc"

    sign_send_request_id = fields.Many2one(
        "sign.send.request",
        required=True,
        ondelete="cascade",
    )
    role_id = fields.Many2one("sign.item.role", string="Role", required=True, readonly=True)
    partner_id = fields.Many2one("res.partner", string="Contact")
    mail_sent_order = fields.Integer(string="Order", default=1)
