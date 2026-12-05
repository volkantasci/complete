# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.whatsapp_utils import ALL_SUPPORTED_MIMES, SUPPORTED_ATTACHMENT_TYPES


class WhatsAppBaseTemplate(models.AbstractModel):
    _name = "whatsapp.base.template"
    _description = "WhatsApp Base Template"
    _inherit = ["mail.thread"]

    name = fields.Char(required=True, string="Name", tracking=True)
    active = fields.Boolean(default=True)
    body = fields.Text(string="Template Body", required=True, tracking=True)
    header_type = fields.Selection(
        [
            ("none", "None"),
            ("text", "Text"),
            ("image", "Image"),
            ("video", "Video"),
            ("document", "Document"),
        ],
        string="Header Type",
        default="none",
        required=True,
    )
    header_text = fields.Char(string="Template Header Text", size=60)
    header_attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        copy=False,
        string="Header Attachment",
    )
    footer_text = fields.Char(string="Footer Message", size=60)
    allowed_user_ids = fields.Many2many(
        comodel_name="res.users",
        domain=[("share", "=", False)],
        string="Users",
    )

    @api.onchange("header_type")
    def _onchange_base_header_type(self):
        for rec in self:
            if rec.header_type != "text":
                rec.header_text = False
            if rec.header_type not in ("image", "video", "document"):
                rec.header_attachment_id = False

    @api.constrains("header_type", "header_text")
    def _check_header_text_length(self):
        for rec in self:
            if rec.header_type == "text" and rec.header_text and len(rec.header_text) > 60:
                raise ValidationError(_("Header text cannot exceed 60 characters."))

    @api.constrains("header_type", "header_attachment_id")
    def _check_header_attachment_mime(self):
        for rec in self:
            att = rec.header_attachment_id
            if not att or rec.header_type not in ("image", "video", "document"):
                continue
            mime = (att.mimetype or "").split(";")[0].strip().lower()
            allowed = SUPPORTED_ATTACHMENT_TYPES.get(rec.header_type, ())
            if mime and mime not in allowed and mime not in ALL_SUPPORTED_MIMES:
                raise ValidationError(
                    _(
                        "Attachment type '%(mime)s' is not supported for header type '%(htype)s'.",
                        mime=mime,
                        htype=rec.header_type,
                    )
                )

    def _own_header_attachments(self):
        for rec in self:
            att = rec.header_attachment_id
            if att and (att.res_model != rec._name or att.res_id != rec.id):
                copied = att.sudo().copy({"res_model": rec._name, "res_id": rec.id})
                super(WhatsAppBaseTemplate, rec).write({"header_attachment_id": copied.id})

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._own_header_attachments()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "header_attachment_id" in vals:
            self._own_header_attachments()
        return res

    def copy(self, default=None):
        default = dict(default or {})
        copied = super().copy(default)
        for src, dst in zip(self, copied, strict=True):
            if src.header_attachment_id and "header_attachment_id" not in default:
                att_copy = src.header_attachment_id.sudo().copy(
                    {"res_model": dst._name, "res_id": dst.id}
                )
                dst.header_attachment_id = att_copy.id
        return copied


class WhatsAppBaseTemplateButton(models.AbstractModel):
    _name = "whatsapp.base.template.button"
    _description = "WhatsApp Base Template Button"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    name = fields.Char(string="Button Text", required=True, size=25)
    button_type = fields.Selection(
        [
            ("quick_reply", "Quick Reply"),
            ("url", "Visit Website"),
        ],
        string="Type",
        default="quick_reply",
        required=True,
    )
    website_url = fields.Char(string="Website URL")

    @api.onchange("website_url")
    def _onchange_normalize_website_url(self):
        for btn in self:
            raw = (btn.website_url or "").strip()
            if not raw:
                continue
            if raw.startswith("/"):
                base = (
                    self.env["ir.config_parameter"].sudo().get_param("web.base.url", "").rstrip("/")
                )
                btn.website_url = f"{base}{raw}" if base else raw
            elif not raw.startswith(("http://", "https://")):
                btn.website_url = f"https://{raw}"
