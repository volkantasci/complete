# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..tools.whatsapp_api import WhatsAppApi, WhatsAppError
from ..tools.whatsapp_utils import RTL_LANG_PREFIXES, format_wa_phone, format_whatsapp_text

LANG_CODE_SELECTION = [
    ("af", "Afrikaans"),
    ("ar", "Arabic"),
    ("bg", "Bulgarian"),
    ("ca", "Catalan"),
    ("cs", "Czech"),
    ("da", "Danish"),
    ("de", "German"),
    ("el", "Greek"),
    ("en", "English"),
    ("en_GB", "English (UK)"),
    ("en_US", "English (US)"),
    ("es", "Spanish"),
    ("es_ES", "Spanish (SPA)"),
    ("es_MX", "Spanish (MEX)"),
    ("fa", "Persian"),
    ("fi", "Finnish"),
    ("fr", "French"),
    ("he", "Hebrew"),
    ("hi", "Hindi"),
    ("hr", "Croatian"),
    ("hu", "Hungarian"),
    ("id", "Indonesian"),
    ("it", "Italian"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("nl", "Dutch"),
    ("nb", "Norwegian"),
    ("pl", "Polish"),
    ("pt_BR", "Portuguese (BR)"),
    ("pt_PT", "Portuguese (POR)"),
    ("ro", "Romanian"),
    ("ru", "Russian"),
    ("sk", "Slovak"),
    ("sv", "Swedish"),
    ("th", "Thai"),
    ("tr", "Turkish"),
    ("uk", "Ukrainian"),
    ("ur", "Urdu"),
    ("vi", "Vietnamese"),
    ("zh_CN", "Chinese (CHN)"),
    ("zh_TW", "Chinese (TAI)"),
]

PLACEHOLDER_RE = re.compile(r"\{\{([^{}]+)\}\}")
NAMED_VAR_RE = re.compile(r"^[a-z][a-z0-9_]*$")
LAT_RE = re.compile(r"^-?(?:90(?:\.0+)?|(?:[0-8]?\d)(?:\.\d+)?)$")
LNG_RE = re.compile(r"^-?(?:180(?:\.0+)?|(?:1[0-7]\d|[0-9]?\d)(?:\.\d+)?)$")


def _slugify_template_name(raw_name):
    text = re.sub(r"[^a-zA-Z0-9]+", "_", (raw_name or "template").strip().lower())
    text = re.sub(r"_+", "_", text).strip("_")
    return text or "template"


class WhatsAppTemplate(models.Model):
    _name = "whatsapp.template"
    _description = "WhatsApp Template"
    _inherit = ["whatsapp.base.template"]
    _order = "sequence asc, write_date desc, id"

    _unique_name_lang_account = models.Constraint(
        "UNIQUE(template_name, lang_code, wa_account_id)",
        "A template with this name and language already exists for the selected account.",
    )

    sequence = fields.Integer(default=0)
    template_name = fields.Char(
        string="Template Name",
        compute="_calc_template_name",
        store=True,
        readonly=False,
        copy=False,
    )
    wa_account_id = fields.Many2one(
        "whatsapp.account",
        string="Account",
        ondelete="cascade",
        default=lambda self: self._default_wa_account_id(),
    )
    wa_template_uid = fields.Char(string="WhatsApp Template UID", copy=False, readonly=True)
    error_msg = fields.Char(string="Error Message", readonly=True)
    model_id = fields.Many2one(
        "ir.model",
        string="Applies to",
        required=True,
        ondelete="cascade",
        default=lambda self: self.env["ir.model"]._get_id("res.partner"),
    )
    model = fields.Char(
        string="Related Document Model",
        related="model_id.model",
        store=True,
        readonly=True,
    )
    use_default_recipient = fields.Boolean(string="Default Recipient", default=True)
    phone_field = fields.Char(
        string="Phone Field",
        compute="_calc_phone_field",
        store=True,
        readonly=False,
    )
    lang_code = fields.Selection(
        LANG_CODE_SELECTION,
        string="Language",
        default="en",
        required=True,
    )
    template_type = fields.Selection(
        [
            ("authentication", "Authentication"),
            ("marketing", "Marketing"),
            ("utility", "Utility"),
        ],
        string="Category",
        default="marketing",
        required=True,
        tracking=True,
    )
    status = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending", "Pending"),
            ("in_appeal", "In Appeal"),
            ("approved", "Approved"),
            ("paused", "Paused"),
            ("disabled", "Disabled"),
            ("rejected", "Rejected"),
            ("pending_deletion", "Pending Deletion"),
            ("deleted", "Deleted"),
            ("limit_exceeded", "Limit Exceeded"),
        ],
        string="Status",
        default="draft",
        copy=False,
        tracking=True,
    )
    quality = fields.Selection(
        [
            ("none", "None"),
            ("red", "Red"),
            ("yellow", "Yellow"),
            ("green", "Green"),
        ],
        string="Quality",
        default="none",
        copy=False,
        tracking=True,
    )
    quality_score = fields.Selection(
        [("0", "None"), ("1", "Red"), ("2", "Yellow"), ("3", "Green")],
        string="Quality Stars",
        compute="_calc_quality_score",
    )
    header_type = fields.Selection(
        selection_add=[("location", "Location")],
        ondelete={"location": "set default"},
    )
    report_id = fields.Many2one(
        "ir.actions.report",
        string="Report",
        domain="[('model', '=', model)]",
    )
    variable_type = fields.Selection(
        [("positional", "Number"), ("named", "Name")],
        string="Variable Type",
        default="positional",
        required=True,
    )
    variable_ids = fields.One2many(
        "whatsapp.template.variable",
        "wa_template_id",
        string="Template Variables",
        copy=True,
    )
    button_ids = fields.One2many(
        "whatsapp.template.button",
        "wa_template_id",
        string="Buttons",
        copy=True,
    )
    warning_message = fields.Text(string="Warning Message", compute="_calc_warning_message")
    messages_count = fields.Integer(string="WhatsApp Messages", compute="_calc_messages_count")
    wa_action_id = fields.Many2one("ir.actions.act_window", string="Contextual Action", copy=False)
    has_action = fields.Boolean(string="Has Multi Action", compute="_calc_has_action")

    @api.model
    def _default_wa_account_id(self):
        return self.env["whatsapp.account"].search(
            [("allowed_company_ids", "in", self.env.companies.ids)], limit=1
        )

    @api.depends("name", "active", "status", "wa_account_id", "wa_account_id.name")
    def _compute_display_name(self):
        for tpl in self:
            if not tpl.name:
                tpl.display_name = ""
                continue
            label = tpl.name
            if tpl.wa_account_id and tpl.wa_account_id.name:
                label = f"{label} [{tpl.wa_account_id.name}]"
            if not tpl.active:
                label = f"{label} {_('(Archived)')}"
            elif tpl.status != "approved":
                label = f"{label} {_('(Draft)')}"
            tpl.display_name = label

    def copy(self, default=None):
        default = dict(default or {})
        if not self.name and "name" not in default:
            default["name"] = _("Unnamed (copy)")
        return super().copy(default)

    @api.depends("name", "status", "wa_template_uid")
    def _calc_template_name(self):
        for tpl in self:
            if tpl.status == "draft" and not tpl.wa_template_uid:
                tpl.template_name = _slugify_template_name(tpl.name)

    @api.depends("model_id", "use_default_recipient")
    def _calc_phone_field(self):
        for tpl in self:
            if tpl.use_default_recipient and tpl.model and tpl.model in self.env:
                safe_fields = self.env[tpl.model]._wa_get_safe_phone_fields()
                tpl.phone_field = safe_fields[0] if safe_fields else "phone"
            elif not tpl.phone_field:
                tpl.phone_field = "phone"

    @api.depends("quality")
    def _calc_quality_score(self):
        mapping = {"none": "0", "red": "1", "yellow": "2", "green": "3"}
        for tpl in self:
            tpl.quality_score = mapping.get(tpl.quality or "none", "0")

    @api.depends(
        "button_ids.website_url", "button_ids.has_invalid_number", "button_ids.button_type"
    )
    def _calc_warning_message(self):
        for tpl in self:
            warnings = []
            for btn in tpl.button_ids:
                if btn.button_type == "phone_number" and btn.has_invalid_number:
                    warnings.append(_('- The phone number set in "Buttons" does not look correct.'))
                elif btn.button_type == "url" and (btn.website_url or "").startswith("/"):
                    warnings.append(
                        _(
                            '- Relative URL "%(url)s" will automatically be prefixed '
                            "with the base URL.",
                            url=btn.website_url,
                        )
                    )
            tpl.warning_message = "\n".join(dict.fromkeys(warnings)) if warnings else False

    def _calc_messages_count(self):
        Msg = self.env["whatsapp.message"]
        for tpl in self:
            tpl.messages_count = Msg.search_count([("wa_template_id", "=", tpl.id)])

    @api.depends("wa_action_id")
    def _calc_has_action(self):
        for tpl in self:
            tpl.has_action = bool(tpl.wa_action_id)

    @api.onchange("wa_account_id")
    def _onchange_wa_account_reset(self):
        self.status = "draft"
        self.quality = "none"
        self.wa_template_uid = False

    @api.onchange("model_id", "header_type")
    def _onchange_model_or_header(self):
        if self.header_type != "document" or (
            self.report_id and self.report_id.model != self.model
        ):
            self.report_id = False

    @api.constrains("model_id")
    def _check_model_not_used_by_server_action(self):
        ServerAction = self.env["ir.actions.server"].sudo()
        for tpl in self:
            linked = ServerAction.search(
                [("state", "=", "whatsapp"), ("wa_template_id", "=", tpl.id)],
                limit=1,
            )
            if linked and linked.model_id != tpl.model_id:
                raise UserError(
                    _(
                        "Cannot change the target model of template '%(name)s' while it is used by "
                        "server action '%(action)s'.",
                        name=tpl.name,
                        action=linked.name,
                    )
                )

    @api.constrains("phone_field", "model_id")
    def _check_phone_field_safety(self):
        if self.env.is_superuser() or self.env.user.has_group("base.group_system"):
            return
        for tpl in self:
            if not tpl.phone_field or not tpl.model or tpl.model not in self.env:
                continue
            target_model = self.env[tpl.model]
            target_model.check_access("read")
            allowed = set(target_model._wa_get_safe_phone_fields())
            if tpl.phone_field not in allowed:
                raise AccessError(
                    _(
                        "Field '%(field)s' is not in the allowed phone fields for %(model)s.",
                        field=tpl.phone_field,
                        model=tpl.model,
                    )
                )

    @api.constrains("header_type", "header_text", "body", "variable_type")
    def _check_placeholders_and_limits(self):
        for tpl in self:
            # Validate body placeholders
            body_tokens = PLACEHOLDER_RE.findall(tpl.body or "")
            if tpl.variable_type == "positional":
                nums = []
                for tok in body_tokens:
                    if not tok.isdigit():
                        raise ValidationError(
                            _("Positional templates only allow numeric placeholders like {{1}}.")
                        )
                    nums.append(int(tok))
                unique_nums = sorted(set(nums))
                if unique_nums and unique_nums != list(range(1, len(unique_nums) + 1)):
                    raise ValidationError(
                        _(
                            "Positional placeholders must start at {{1}} and increase sequentially "
                            "without gaps."
                        )
                    )
                if len(unique_nums) > 10:
                    raise ValidationError(_("Templates support at most 10 body variables."))
                if tpl.header_type == "text":
                    h_tokens = PLACEHOLDER_RE.findall(tpl.header_text or "")
                    if any(t != "1" for t in h_tokens) or len(set(h_tokens)) > 1:
                        raise ValidationError(
                            _("Positional text headers may contain at most one placeholder: {{1}}.")
                        )
            else:
                for tok in body_tokens:
                    if not NAMED_VAR_RE.match(tok):
                        raise ValidationError(
                            _(
                                "Named placeholder '{{%(tok)s}}' must use lowercase letters, "
                                "digits, and underscores only.",
                                tok=tok,
                            )
                        )
                if len(set(body_tokens)) > 10:
                    raise ValidationError(_("Templates support at most 10 body variables."))
                if tpl.header_type == "text":
                    h_tokens = PLACEHOLDER_RE.findall(tpl.header_text or "")
                    if len(set(h_tokens)) > 1 or any(not NAMED_VAR_RE.match(t) for t in h_tokens):
                        raise ValidationError(
                            _("Text headers may contain at most one valid named placeholder.")
                        )

    @api.constrains("button_ids")
    def _check_button_limits(self):
        for tpl in self:
            if len(tpl.button_ids) > 10:
                raise ValidationError(_("A WhatsApp template can have at most 10 buttons."))
            url_count = len(tpl.button_ids.filtered(lambda b: b.button_type == "url"))
            if url_count > 2:
                raise ValidationError(
                    _("A WhatsApp template can have at most 2 website URL buttons.")
                )
            phone_count = len(tpl.button_ids.filtered(lambda b: b.button_type == "phone_number"))
            if phone_count > 1:
                raise ValidationError(
                    _("A WhatsApp template can have at most 1 Call Number button.")
                )

    def _desired_variable_specs(self):
        self.ensure_one()
        specs = []
        if self.header_type == "text":
            h_tokens = list(dict.fromkeys(PLACEHOLDER_RE.findall(self.header_text or "")))
            for tok in h_tokens[:1]:
                specs.append(("header", f"{{{{{tok}}}}}", False, "Header Sample"))
        elif self.header_type == "location":
            for key, demo in (
                ("name", "Studio Showroom"),
                ("address", "120 Market Street"),
                ("latitude", "50.8503"),
                ("longitude", "4.3517"),
            ):
                specs.append(("location", key, False, demo))

        body_tokens = list(dict.fromkeys(PLACEHOLDER_RE.findall(self.body or "")))
        for tok in body_tokens:
            specs.append(("body", f"{{{{{tok}}}}}", False, f"Sample {tok}"))

        for btn in self.button_ids:
            if btn.button_type == "url" and btn.url_type == "dynamic":
                specs.append(("button", btn.name, btn.id, "sample-ref"))
        return specs

    def _sync_template_variables(self):
        Var = self.env["whatsapp.template.variable"]
        for tpl in self:
            desired = tpl._desired_variable_specs()
            existing_map = {
                (v.line_type, v.name, v.button_id.id or False): v for v in tpl.variable_ids
            }
            keep_ids = set()
            for ltype, name, btn_id, default_demo in desired:
                key = (ltype, name, btn_id)
                if key in existing_map:
                    keep_ids.add(existing_map[key].id)
                else:
                    created = Var.create(
                        {
                            "wa_template_id": tpl.id,
                            "line_type": ltype,
                            "name": name,
                            "button_id": btn_id,
                            "field_type": "free_text",
                            "demo_value": default_demo,
                        }
                    )
                    keep_ids.add(created.id)
            to_remove = tpl.variable_ids.filtered(lambda v, keep=keep_ids: v.id not in keep)
            if to_remove:
                to_remove.unlink()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("wa_skip_var_sync"):
            records._sync_template_variables()
        return records

    def write(self, vals):
        res = super().write(vals)
        sync_triggers = {"body", "header_type", "header_text", "button_ids", "variable_type"}
        if sync_triggers & set(vals) and not self.env.context.get("wa_skip_var_sync"):
            self._sync_template_variables()
        return res

    def _check_free_text_limit(self):
        for tpl in self:
            free_body = tpl.variable_ids.filtered(
                lambda v: v.line_type == "body" and v.field_type == "free_text"
            )
            if len(free_body) > 10:
                raise ValidationError(_("At most 10 free-text body variables are supported."))

    def button_submit_template(self):
        self.ensure_one()
        if not self.wa_account_id:
            raise UserError(_("Select a WhatsApp Business Account before submitting."))
        if self.header_type == "document" and not (self.header_attachment_id or self.report_id):
            raise ValidationError(
                _("Document headers require either a sample attachment or a PDF Report.")
            )
        self._check_free_text_limit()
        api_client = WhatsAppApi(self.wa_account_id)
        payload = {
            "name": self.template_name,
            "language": self.lang_code,
            "category": self.template_type.upper(),
            "components": [{"type": "BODY", "text": self.body}],
        }
        try:
            resp = api_client.submit_template(payload)
        except WhatsAppError as exc:
            self.write({"error_msg": exc.error_message})
            raise UserError(exc.error_message) from exc
        new_status = (resp.get("status") or "pending").lower()
        vals = {
            "wa_template_uid": str(resp.get("id") or f"wa_tpl_{self.id}"),
            "status": new_status if new_status in ("pending", "approved") else "pending",
            "error_msg": False,
        }
        if vals["status"] == "approved":
            vals["quality"] = "green"
        self.write(vals)
        return True

    def button_sync_template(self):
        self.ensure_one()
        if not self.wa_account_id or not self.wa_template_uid:
            raise UserError(_("This template has not been submitted to a WhatsApp Account yet."))
        api_client = WhatsAppApi(self.wa_account_id)
        try:
            data = api_client.get_template_data(self.wa_template_uid)
        except WhatsAppError as exc:
            raise UserError(exc.error_message) from exc
        status = (data.get("status") or self.status).lower()
        qscore = ((data.get("quality_score") or {}).get("score") or "none").lower()
        if qscore not in ("none", "red", "yellow", "green"):
            qscore = "none"
        self.write({"status": status, "quality": qscore})
        return True

    def button_reset_to_draft(self):
        self.write({"status": "draft", "error_msg": False})
        return True

    def button_create_action(self):
        self.ensure_one()
        if self.status != "approved":
            raise UserError(_("Only approved templates can enable Multi-record sending."))
        if self.wa_action_id:
            return True
        action = (
            self.env["ir.actions.act_window"]
            .sudo()
            .create(
                {
                    "name": _("WhatsApp Message"),
                    "res_model": "whatsapp.composer",
                    "view_mode": "form",
                    "target": "new",
                    "binding_model_id": self.model_id.id,
                    "binding_view_types": "list,form",
                    "context": str({"default_wa_template_id": self.id}),
                }
            )
        )
        self.wa_action_id = action.id
        return True

    def button_delete_action(self):
        for tpl in self:
            if tpl.wa_action_id:
                action = tpl.wa_action_id.sudo()
                tpl.wa_action_id = False
                action.unlink()
        return True

    def action_open_messages(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("whatsapp.action_whatsapp_message")
        action["domain"] = [("wa_template_id", "=", self.id)]
        return action

    def action_open_preview(self):
        self.ensure_one()
        preview = self.env["whatsapp.preview"].create({"wa_template_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": _("Template Preview"),
            "res_model": "whatsapp.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "new",
            "context": {"dialog_size": "medium"},
        }

    def get_template_demo_values(self):
        self.ensure_one()
        return {f"{v.line_type}:{v.name}": v.demo_value or "" for v in self.variable_ids}

    def _resolve_variable_value(self, var, record=None, free_text_map=None, demo_fallback=False):
        free_text_map = free_text_map or {}
        if var.field_type == "free_text":
            val = free_text_map.get(var.id) or free_text_map.get(f"{var.line_type}:{var.name}")
            if val:
                return str(val)
            return var.demo_value or "" if demo_fallback else (var.demo_value or "")
        if var.field_type == "user_name":
            return self.env.user.name or ""
        if var.field_type == "user_phone":
            phone = self.env.user.phone or (
                self.env.user.partner_id.phone if self.env.user.partner_id else ""
            )
            if not phone and not demo_fallback:
                raise ValidationError(
                    _(
                        "Your user profile does not have a phone number configured "
                        "for this template."
                    )
                )
            return phone or (var.demo_value or "")
        if var.field_type == "portal_url":
            if record:
                return record._whatsapp_get_portal_url()
            return var.demo_value or self.get_base_url()
        if var.field_type == "field" and var.field_name and record:
            cur = record
            for part in var.field_name.split("."):
                if not cur or part not in cur._fields:
                    cur = ""
                    break
                cur = cur[part]
                if isinstance(cur, models.BaseModel):
                    cur = cur[:1]
            if isinstance(cur, models.BaseModel):
                return cur.display_name or ""
            return str(cur) if cur not in (False, None) else (var.demo_value or "")
        return var.demo_value or ""

    def _get_formatted_body(self, demo_fallback=False, variable_values=None, record=None):
        self.ensure_one()
        text = self.body or ""
        body_vars = self.variable_ids.filtered(lambda v: v.line_type == "body")
        for var in body_vars:
            val = self._resolve_variable_value(
                var, record=record, free_text_map=variable_values, demo_fallback=demo_fallback
            )
            text = text.replace(var.name, val)
        return format_whatsapp_text(text)

    def _get_formatted_header(self, demo_fallback=False, variable_values=None, record=None):
        self.ensure_one()
        if self.header_type != "text":
            return ""
        text = self.header_text or ""
        for var in self.variable_ids.filtered(lambda v: v.line_type == "header"):
            val = self._resolve_variable_value(
                var, record=record, free_text_map=variable_values, demo_fallback=demo_fallback
            )
            text = text.replace(var.name, val)
        return text

    def _get_preview_context(self, record=None, free_text_map=None, demo_fallback=True):
        self.ensure_one()
        buttons = []
        for btn in self.button_ids:
            buttons.append(
                {
                    "name": btn.name,
                    "button_type": btn.button_type,
                    "website_url": btn.website_url or "",
                    "call_number": btn.call_number or "",
                }
            )
        is_rtl = (self.lang_code or "en").startswith(RTL_LANG_PREFIXES)
        return {
            "header_type": self.header_type,
            "header_text": self._get_formatted_header(
                demo_fallback=demo_fallback, variable_values=free_text_map, record=record
            ),
            "header_attachment_id": self.header_attachment_id,
            "body_html": self._get_formatted_body(
                demo_fallback=demo_fallback, variable_values=free_text_map, record=record
            ),
            "footer_text": self.footer_text or "",
            "buttons": buttons[:3] if len(buttons) <= 3 else buttons[:2],
            "has_more_buttons": len(buttons) > 3,
            "is_rtl": is_rtl,
            "is_interactive_list": False,
            "list_button_label": "",
        }

    def _get_send_template_vals(self, record, whatsapp_message):
        self.ensure_one()
        free_map = (whatsapp_message.free_text_json or {}) if whatsapp_message else {}
        body_params = []
        for var in self.variable_ids.filtered(lambda v: v.line_type == "body"):
            val = self._resolve_variable_value(
                var, record=record, free_text_map=free_map, demo_fallback=True
            )
            param = {"type": "text", "text": val}
            if self.variable_type == "named":
                param["parameter_name"] = var.name.strip("{}")
            body_params.append(param)
        components = []
        if body_params:
            components.append({"type": "body", "parameters": body_params})
        return {
            "name": self.template_name,
            "language": {"code": self.lang_code},
            "components": components,
        }

    @api.model
    def _can_use_whatsapp(self, model_name):
        if not model_name:
            return False
        if self.env.user.has_group("whatsapp.group_whatsapp_admin"):
            return bool(
                self.sudo().search_count(
                    [
                        ("model", "=", model_name),
                        ("status", "=", "approved"),
                        ("quality", "!=", "red"),
                    ]
                )
            )
        return bool(self._find_default_for_model(model_name))

    @api.model
    def _find_default_for_model(self, model_name):
        if not model_name:
            return self.browse()
        return self.search(
            [
                ("model", "=", model_name),
                ("status", "=", "approved"),
                ("quality", "!=", "red"),
            ],
            limit=1,
        )


class WhatsAppTemplateVariable(models.Model):
    _name = "whatsapp.template.variable"
    _description = "WhatsApp Template Variable"
    _order = "line_type desc, name, id"

    _unique_var_per_template = models.Constraint(
        "UNIQUE(name, line_type, wa_template_id, button_id)",
        "Duplicate variable definition on the same template.",
    )

    name = fields.Char(string="Placeholder", required=True)
    wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="Template",
        required=True,
        ondelete="cascade",
    )
    button_id = fields.Many2one(
        "whatsapp.template.button",
        string="Button",
        ondelete="cascade",
    )
    model = fields.Char(related="wa_template_id.model", readonly=True)
    line_type = fields.Selection(
        [
            ("button", "Button"),
            ("header", "Header"),
            ("location", "Location"),
            ("body", "Body"),
        ],
        string="Location",
        default="body",
        required=True,
    )
    field_type = fields.Selection(
        [
            ("free_text", "Free Text"),
            ("field", "Field of Model"),
            ("portal_url", "Portal Link"),
            ("user_name", "User Name"),
            ("user_phone", "User Phone"),
        ],
        string="Type",
        default="free_text",
        required=True,
    )
    field_name = fields.Char(string="Field")
    demo_value = fields.Char(string="Sample Value", required=True, default="Sample")
    display_label = fields.Char(string="Name", compute="_calc_display_label")

    @api.depends("line_type", "name", "button_id.name")
    def _calc_display_label(self):
        for var in self:
            if var.line_type == "header":
                var.display_label = _("Header")
            elif var.line_type == "location":
                var.display_label = f"Location - {var.name}"
            elif var.line_type == "button":
                var.display_label = f"Button - {var.button_id.name or var.name}"
            else:
                var.display_label = f"Body - {var.name}"

    @api.constrains("line_type", "name", "demo_value")
    def _check_location_coordinates(self):
        for var in self:
            if var.line_type != "location":
                continue
            val = (var.demo_value or "").strip()
            if var.name == "latitude" and not LAT_RE.match(val):
                raise ValidationError(_("Latitude must be a decimal number between -90 and 90."))
            if var.name == "longitude" and not LNG_RE.match(val):
                raise ValidationError(_("Longitude must be a decimal number between -180 and 180."))

    def _assert_safe_field_permission(self, model_name, field_name):
        if self.env.is_superuser() or self.env.user.has_group("base.group_system"):
            return
        if not model_name or model_name not in self.env or not field_name:
            return
        target = self.env[model_name]
        target.check_access("read")
        allowed = target._get_whatsapp_safe_fields()
        if field_name not in allowed:
            raise AccessError(
                _(
                    "Field '%(field)s' is not permitted for non-system "
                    "administrators on %(model)s.",
                    field=field_name,
                    model=model_name,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        if not (self.env.is_superuser() or self.env.user.has_group("base.group_system")):
            for vals in vals_list:
                if vals.get("field_type") == "field" and vals.get("field_name"):
                    tpl = self.env["whatsapp.template"].browse(vals.get("wa_template_id"))
                    self._assert_safe_field_permission(tpl.model, vals.get("field_name"))
        return super().create(vals_list)

    def write(self, vals):
        if not (self.env.is_superuser() or self.env.user.has_group("base.group_system")):
            if "field_type" in vals or "field_name" in vals or "wa_template_id" in vals:
                for var in self:
                    ftype = vals.get("field_type", var.field_type)
                    fname = vals.get("field_name", var.field_name)
                    tpl_id = vals.get("wa_template_id", var.wa_template_id.id)
                    if ftype == "field" and fname:
                        tpl = self.env["whatsapp.template"].browse(tpl_id)
                        self._assert_safe_field_permission(tpl.model, fname)
        return super().write(vals)

    @api.constrains("field_type", "field_name", "wa_template_id")
    def _check_field_name_safety(self):
        for var in self:
            if var.field_type != "field":
                continue
            if not var.field_name:
                raise ValidationError(_("Specify a model field when Type is 'Field of Model'."))
            model_name = var.wa_template_id.model
            if not model_name or model_name not in self.env:
                continue
            cur = self.env[model_name]
            for part in var.field_name.split("."):
                if part not in cur._fields:
                    raise ValidationError(
                        _(
                            "Field '%(part)s' does not exist on model '%(model)s'.",
                            part=part,
                            model=cur._name,
                        )
                    )
                fld = cur._fields[part]
                if fld.relational and fld.comodel_name in self.env:
                    cur = self.env[fld.comodel_name]


class WhatsAppTemplateButton(models.Model):
    _name = "whatsapp.template.button"
    _description = "WhatsApp Template Button"
    _inherit = ["whatsapp.base.template.button"]

    _unique_name_per_template = models.Constraint(
        "UNIQUE(name, wa_template_id)",
        "Button labels must be unique within a template.",
    )

    wa_template_id = fields.Many2one(
        "whatsapp.template",
        string="Template",
        required=True,
        ondelete="cascade",
    )
    button_type = fields.Selection(
        selection_add=[("phone_number", "Call Number")],
        ondelete={"phone_number": "set default"},
    )
    url_type = fields.Selection(
        [("static", "Static"), ("dynamic", "Dynamic")],
        string="URL Type",
        default="static",
    )
    call_number = fields.Char(string="Call Number")
    has_invalid_number = fields.Boolean(
        string="Has Invalid Phone Number",
        compute="_calc_has_invalid_number",
    )
    variable_ids = fields.One2many(
        "whatsapp.template.variable",
        "button_id",
        string="Button Variables",
    )

    @api.depends("button_type", "call_number")
    def _calc_has_invalid_number(self):
        for btn in self:
            if btn.button_type != "phone_number":
                btn.has_invalid_number = False
            elif not btn.call_number:
                btn.has_invalid_number = True
            else:
                btn.has_invalid_number = not bool(
                    format_wa_phone(btn.call_number, force_format="E164", raise_exception=False)
                )

    @api.model_create_multi
    def create(self, vals_list):
        buttons = super().create(vals_list)
        if not self.env.context.get("wa_skip_var_sync"):
            buttons.mapped("wa_template_id")._sync_template_variables()
        return buttons

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get("wa_skip_var_sync"):
            self.mapped("wa_template_id")._sync_template_variables()
        return res

    def unlink(self):
        templates = self.mapped("wa_template_id")
        res = super().unlink()
        if not self.env.context.get("wa_skip_var_sync"):
            templates.exists()._sync_template_variables()
        return res
