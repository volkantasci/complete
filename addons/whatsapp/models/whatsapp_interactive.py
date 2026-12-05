# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.whatsapp_utils import format_whatsapp_text

FORBIDDEN_HEADER_MD_RE = re.compile(r"(\*|_|\~|```)")


class WhatsAppInteractive(models.Model):
    _name = "whatsapp.interactive"
    _description = "WhatsApp Interactive Template"
    _inherit = ["whatsapp.base.template"]
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    interactive_type = fields.Selection(
        [
            ("list", "List of detailed options"),
            ("button", "List of replies"),
            ("cta_url", "Call-to-action button"),
        ],
        string="Type",
        default="list",
        required=True,
    )
    list_button_label = fields.Char(string="Button Label", size=20, default="Show options")
    button_ids = fields.One2many(
        "whatsapp.interactive.button",
        "wa_interactive_id",
        string="Buttons",
        copy=True,
    )

    @api.onchange("interactive_type")
    def _onchange_interactive_type(self):
        if self.interactive_type in ("list", "cta_url") and self.header_type not in (
            "none",
            "text",
        ):
            self.header_type = "none"
            self.header_attachment_id = False
        self.button_ids = [(5, 0, 0)]

    @api.constrains(
        "interactive_type",
        "header_type",
        "header_text",
        "body",
        "footer_text",
        "list_button_label",
        "button_ids",
    )
    def _validate_interactive_rules(self):
        for rec in self:
            if rec.interactive_type in ("list", "cta_url") and rec.header_type not in (
                "none",
                "text",
            ):
                raise ValidationError(
                    _(
                        "Interactive templates of type '%(itype)s' only allow "
                        "None or Text headers.",
                        itype=rec.interactive_type,
                    )
                )
            if (
                rec.header_type == "text"
                and rec.header_text
                and FORBIDDEN_HEADER_MD_RE.search(rec.header_text)
            ):
                raise ValidationError(
                    _("Interactive header text cannot contain WhatsApp formatting characters.")
                )
            if len(rec.body or "") > 4096:
                raise ValidationError(_("Interactive message body cannot exceed 4,096 characters."))
            if rec.footer_text and len(rec.footer_text) > 60:
                raise ValidationError(_("Interactive footer cannot exceed 60 characters."))
            if rec.interactive_type == "list" and len(rec.list_button_label or "") > 20:
                raise ValidationError(_("List Button Label cannot exceed 20 characters."))

            buttons = rec.button_ids.sorted(key=lambda b: (b.sequence, b.id))
            if not buttons:
                raise ValidationError(
                    _("An interactive template requires at least one button or option.")
                )

            if rec.interactive_type == "cta_url":
                url_btns = buttons.filtered(lambda b: b.button_type == "url")
                if len(buttons) != 1 or len(url_btns) != 1:
                    raise ValidationError(
                        _("Call-to-action templates require exactly 1 Website URL button.")
                    )
                if len(url_btns.name or "") > 20:
                    raise ValidationError(_("CTA button label cannot exceed 20 characters."))
                if len(url_btns.website_url or "") > 2000:
                    raise ValidationError(_("Website URL cannot exceed 2,000 characters."))
            elif rec.interactive_type == "button":
                if len(buttons) > 3:
                    raise ValidationError(
                        _("List of replies supports at most 3 quick-reply buttons.")
                    )
                seen_names = set()
                for btn in buttons:
                    if len(btn.name or "") > 20:
                        raise ValidationError(
                            _("Quick reply button label cannot exceed 20 characters.")
                        )
                    key = (btn.name or "").strip().lower()
                    if key in seen_names:
                        raise ValidationError(_("Quick reply button labels must be unique."))
                    seen_names.add(key)
            elif rec.interactive_type == "list":
                sections = buttons.filtered(lambda b: b.button_type == "section")
                options = buttons.filtered(lambda b: b.button_type != "section")
                if len(sections) > 10:
                    raise ValidationError(
                        _("A list interactive message allows at most 10 sections.")
                    )
                if len(options) > 10 or len(options) < 1:
                    raise ValidationError(
                        _("A list interactive message requires between 1 and 10 options.")
                    )
                if sections and buttons[0].button_type != "section":
                    raise ValidationError(
                        _("When sections are used, the first row must be a section.")
                    )
                if buttons[-1].button_type == "section":
                    raise ValidationError(
                        _("A list interactive message cannot end with a section.")
                    )
                prev_section = False
                for btn in buttons:
                    is_sec = btn.button_type == "section"
                    if is_sec and prev_section:
                        raise ValidationError(
                            _("Two sections cannot appear consecutively without options.")
                        )
                    prev_section = is_sec
                    if len(btn.name or "") > 24:
                        raise ValidationError(
                            _("List option or section title cannot exceed 24 characters.")
                        )
                    if btn.description and len(btn.description) > 72:
                        raise ValidationError(
                            _("List option description cannot exceed 72 characters.")
                        )

    def _get_formatted_body(self):
        self.ensure_one()
        return format_whatsapp_text(self.body or "")

    def _get_formatted_footer(self):
        self.ensure_one()
        return self.footer_text or ""

    def _get_preview_values(self):
        self.ensure_one()
        buttons = []
        if self.interactive_type != "list":
            for btn in self.button_ids:
                buttons.append(
                    {
                        "name": btn.name,
                        "button_type": btn.button_type,
                        "website_url": btn.website_url or "",
                        "call_number": "",
                    }
                )
        return {
            "header_type": self.header_type,
            "header_text": self.header_text or "",
            "header_attachment_id": self.header_attachment_id,
            "body_html": self._get_formatted_body(),
            "footer_text": self._get_formatted_footer(),
            "buttons": buttons[:3],
            "has_more_buttons": False,
            "is_rtl": False,
            "is_interactive_list": self.interactive_type == "list",
            "list_button_label": self.list_button_label or _("Show options"),
        }

    def _prepare_send_values(self, attachment=False, wa_account_id=False):
        self.ensure_one()
        payload = {
            "type": self.interactive_type,
            "body": {"text": self.body or ""},
        }
        if self.header_type == "text" and self.header_text:
            payload["header"] = {"type": "text", "text": self.header_text}
        if self.footer_text:
            payload["footer"] = {"text": self.footer_text}
        if self.interactive_type == "cta_url":
            btn = self.button_ids[:1]
            payload["action"] = {
                "name": "cta_url",
                "parameters": {"display_text": btn.name, "url": btn.website_url or ""},
            }
        elif self.interactive_type == "button":
            payload["action"] = {
                "buttons": [
                    {"type": "reply", "reply": {"id": f"btn_{b.id}", "title": b.name}}
                    for b in self.button_ids
                ]
            }
        else:
            sections = []
            current = None
            for b in self.button_ids:
                if b.button_type == "section":
                    current = {"title": b.name, "rows": []}
                    sections.append(current)
                else:
                    if current is None:
                        current = {"title": self.name[:24], "rows": []}
                        sections.append(current)
                    row = {"id": f"opt_{b.id}", "title": b.name}
                    if b.description:
                        row["description"] = b.description
                    current["rows"].append(row)
            payload["action"] = {
                "button": self.list_button_label or _("Show options"),
                "sections": sections,
            }
        return payload

    def action_open_preview(self):
        self.ensure_one()
        preview = self.env["whatsapp.preview"].create({"wa_interactive_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": _("Interactive Preview"),
            "res_model": "whatsapp.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "new",
            "context": {"dialog_size": "medium"},
        }


class WhatsAppInteractiveButton(models.Model):
    _name = "whatsapp.interactive.button"
    _description = "WhatsApp Interactive Button"
    _inherit = ["whatsapp.base.template.button"]

    wa_interactive_id = fields.Many2one(
        "whatsapp.interactive",
        string="Interactive Template",
        required=True,
        ondelete="cascade",
    )
    interactive_type = fields.Selection(
        related="wa_interactive_id.interactive_type",
        string="Interactive Kind",
        readonly=True,
    )
    button_type = fields.Selection(
        selection_add=[("question", "Option"), ("section", "Section")],
        ondelete={"question": "set default", "section": "set default"},
    )
    description = fields.Char(string="Description", size=72)
