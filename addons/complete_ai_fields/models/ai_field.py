# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Configuration of an AI field: target model, target field, prompt and options."""

from __future__ import annotations

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .ai_field_api import (
    DEFAULT_PROMPT_TEMPLATE,
    DEFAULT_SYSTEM_PROMPT,
    TARGET_TTYPES,
    build_messages,
    parse_value,
    render_field_context,
    render_template,
)


def _split_field_list(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(item).strip() for item in raw if str(item).strip()]
    return [item.strip() for item in str(raw).replace("\n", ",").split(",") if item.strip()]


class CompleteAiField(models.Model):
    _name = "complete.ai.field"
    _description = "AI Field Configuration"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Only records of this company can use the configuration. Empty means shared.",
    )
    model_name = fields.Char(
        string="Target Model",
        required=True,
        help="Technical model name, for example res.partner.",
    )
    model_label = fields.Char(string="Model Label", compute="_compute_model_label")
    field_name = fields.Char(
        string="Target Field",
        required=True,
        help="Technical field name on the target model, for example x_ai_summary or comment.",
    )
    field_label = fields.Char(string="Field Label", compute="_compute_field_label")
    field_type = fields.Selection(
        [("char", "Text"), ("other", "Other")],
        string="Field Type",
        compute="_compute_field_type",
    )
    target_type = fields.Char(string="Target Field Type", compute="_compute_field_info")
    instructions = fields.Text(
        string="Prompt",
        required=True,
        translate=True,
        help=(
            "What the AI should write into the target field. Placeholders: "
            "{record_name}, {model_name}, {field_name}, {field_label}. The record "
            "context is added automatically before this text."
        ),
    )
    prompt_template = fields.Text(
        string="Prompt Template",
        translate=True,
        default=DEFAULT_PROMPT_TEMPLATE,
        help=(
            "Wrapper around the configuration. Placeholders: {record_name}, "
            "{model_name}, {field_name}, {field_label}, {instructions}, {context}."
        ),
    )
    system_prompt = fields.Text(
        string="System Instruction",
        translate=True,
        default=DEFAULT_SYSTEM_PROMPT,
    )
    context_field_ids = fields.Many2many(
        "ir.model.fields",
        string="Context Fields",
        help=(
            "Fields of the target model sent to the AI as record context. "
            "Leave empty to send non-empty character and text fields."
        ),
    )
    context_field_names = fields.Char(
        string="Context Field Names",
        help="Comma separated field names; used when the relation is not maintained.",
    )
    max_context_chars = fields.Integer(
        string="Context Size Limit",
        default=6000,
        help="Upper bound for the record context sent to the gateway, in characters.",
    )
    overwrite_mode = fields.Selection(
        selection=[
            ("fill_empty", "Fill only when empty"),
            ("confirm", "Ask before overwriting"),
            ("overwrite", "Always overwrite"),
        ],
        string="Overwrite Policy",
        default="confirm",
        required=True,
    )
    require_permission = fields.Boolean(
        string="Require AI Fields Group",
        default=True,
        help=(
            "When enabled, only members of the Use AI Fields group can generate "
            "values; every internal user with read access can still generate when disabled."
        ),
    )
    last_result = fields.Text(string="Last Generated Value", readonly=True)
    last_run_date = fields.Datetime(string="Last Generated On", readonly=True)
    last_status = fields.Selection(
        selection=[("success", "Success"), ("error", "Error")],
        string="Last Status",
        readonly=True,
    )
    last_error = fields.Text(string="Last Error", readonly=True)
    run_count = fields.Integer(string="Generations", default=0, readonly=True)
    log_count = fields.Integer(string="Logs", compute="_compute_log_count")
    cron_enabled = fields.Boolean(
        string="Scheduled Fill (empty fields)",
        default=False,
        help="Let the daily scheduled action fill this field while it is empty.",
    )
    button_name = fields.Char(
        string="Button Label",
        translate=True,
        help="Label of the generation button shown on the target form view.",
    )

    @api.depends("model_name")
    def _compute_model_label(self):
        for config in self:
            model = self._get_target_model(config.model_name)
            config.model_label = model._description if model is not None else ""

    @api.depends("model_name", "field_name")
    def _compute_field_label(self):
        for config in self:
            field = self._get_target_field(config.model_name, config.field_name)
            config.field_label = field.string if field is not None else ""

    @api.depends("model_name", "field_name")
    def _compute_field_type(self):
        for config in self:
            field = self._get_target_field(config.model_name, config.field_name)
            config.field_type = "char" if field is not None and field.type == "char" else "other"

    @api.depends("model_name", "field_name")
    def _compute_field_info(self):
        for config in self:
            field = self._get_target_field(config.model_name, config.field_name)
            config.target_type = field.type if field is not None else ""

    @api.depends("context_field_ids")
    def _compute_log_count(self):
        counts = (
            self.env["complete.ai.field.log"]
            .sudo()
            ._read_group([("config_id", "in", self.ids)], ["config_id"], ["__count"])
        )
        mapped = {config.id: count for config, count in counts}
        for config in self:
            config.log_count = mapped.get(config.id, 0)

    @api.constrains(
        "model_name", "field_name", "context_field_ids", "overwrite_mode", "max_context_chars"
    )
    def _check_target(self):
        for config in self:
            model_name = (config.model_name or "").strip()
            field_name = (config.field_name or "").strip()
            if not model_name or not field_name:
                raise ValidationError(_("Target model and target field are required."))
            if "." not in model_name or model_name.startswith("x_"):
                raise ValidationError(
                    _("Target model must be a technical model name such as res.partner.")
                )
            if model_name not in self.env:
                raise ValidationError(_("Model %s does not exist.", model_name))
            if field_name not in self.env[model_name]._fields:
                raise ValidationError(
                    _(
                        "Field %(field)s does not exist on model %(model)s.",
                        field=field_name,
                        model=model_name,
                    )
                )
            field = self.env[model_name]._fields[field_name]
            if field.type not in TARGET_TTYPES:
                raise ValidationError(
                    _(
                        "Field %(field)s is a %(type)s field. AI fields support text, "
                        "number, date, checkbox, selection and many2one fields.",
                        field=field_name,
                        type=field.type,
                    )
                )
            if field.type in {"char", "text", "html"} and field.translate:
                raise ValidationError(
                    _(
                        "Field %s is translatable; AI fields only support non-translatable fields.",
                        field_name,
                    )
                )
            if field_name in {
                "active",
                "id",
                "write_date",
                "create_date",
                "create_uid",
                "write_uid",
            }:
                raise ValidationError(_("Field %s cannot be generated by AI.", field_name))
            for context_field in config.context_field_ids:
                if context_field.model != model_name:
                    raise ValidationError(
                        _(
                            "Context field %(field)s does not belong to model %(model)s.",
                            field=context_field.name,
                            model=model_name,
                        )
                    )
            if config.overwrite_mode not in {"fill_empty", "confirm", "overwrite"}:
                raise ValidationError(_("Unsupported overwrite policy: %s", config.overwrite_mode))
            if config.max_context_chars < 100:
                raise ValidationError(_("Context Size Limit must be at least 100 characters."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            for key in ("model_name", "field_name", "context_field_names"):
                if key in vals and isinstance(vals[key], str):
                    vals[key] = vals[key].strip()
        return super().create(vals_list)

    @api.model
    def _get_target_model(self, model_name: str):
        model_name = (model_name or "").strip()
        if not model_name or "." not in model_name or model_name not in self.env:
            return None
        return self.env[model_name]

    @api.model
    def _get_target_field(self, model_name: str, field_name: str):
        model = self._get_target_model(model_name)
        if model is None or not field_name or field_name not in model._fields:
            return None
        return model._fields[field_name]

    def _resolve_context_fields(self) -> list[str]:
        """Return the ordered context field names allowed for this configuration."""
        self.ensure_one()
        model = self._get_target_model(self.model_name)
        if model is None:
            return []
        names = [field.name for field in self.context_field_ids.sorted(lambda f: f.name)]
        if not names:
            names = _split_field_list(self.context_field_names)
        if not names:
            names = [
                name
                for name, field in model._fields.items()
                if field.type in {"char", "text", "html"}
                and not field.translate
                and not field.required
            ]
        allowed = []
        for name in names:
            field = model._fields.get(name)
            if field and field.type in TARGET_TTYPES:
                allowed.append(name)
        return allowed

    def _is_supported_record(self, record) -> bool:
        self.ensure_one()
        if record._name != self.model_name:
            return False
        if self.company_id and "company_id" in record._fields:
            record_company = record.company_id
            if record_company and record_company.id != self.company_id.id:
                return False
        return True

    @api.model
    def _for_record(self, record, config_id: int | None = None):
        """Return configurations that apply to *record*, optionally restricted to one."""
        domain = [("model_name", "=", record._name), ("active", "=", True)]
        if config_id:
            domain.append(("id", "=", config_id))
        configs = self.sudo().search(domain)
        company = record.company_id if "company_id" in record._fields else self.env.company
        return configs.filtered(
            lambda c: not c.company_id or not company or c.company_id == company
        )

    def _check_permission(self):
        self.ensure_one()
        if self.require_permission and not self.env.user.has_group(
            "complete_ai_fields.group_ai_fields_user"
        ):
            raise UserError(
                _(
                    "You are not allowed to generate AI field values. Ask an "
                    "administrator for the Use AI Fields group."
                )
            )

    def _render_prompt(self, record) -> tuple[str, str, str]:
        """Return (system_prompt, user_content, context_text) for *record*."""
        self.ensure_one()
        context_fields = self._resolve_context_fields()
        context_text = render_field_context(
            record, context_fields, max_chars=self.max_context_chars or 6000
        )
        tokens = {
            "record_name": record.display_name or "",
            "model_name": record._name,
            "field_name": self.field_name,
            "field_label": self.field_label or self.field_name,
            "instructions": (self.instructions or "").strip(),
            "context": context_text,
        }
        template = (self.prompt_template or DEFAULT_PROMPT_TEMPLATE).strip()
        prompt_text = render_template(template, tokens).strip()
        messages = build_messages(
            system_prompt=self.system_prompt or DEFAULT_SYSTEM_PROMPT,
            prompt_text=prompt_text,
            context_text=context_text,
        )
        return messages[0]["content"], messages[1]["content"], context_text

    def _has_value(self, record) -> bool:
        self.ensure_one()
        current = record[self.field_name]
        if isinstance(current, models.BaseModel):
            return bool(current)
        return current not in (False, None, "")

    def _call_gateway(self, messages: list[dict[str, str]], record) -> str:
        self.ensure_one()
        result = self.env["complete.ai.gateway"].complete_sync(
            messages,
            usage="ai_field",
            res_model=record._name,
            res_id=record.id or None,
        )
        text = result.get("text") if isinstance(result, dict) else ""
        return text if isinstance(text, str) else ""

    def _log(self, record, status: str, *, raw_output: str = "", error_message: str = "") -> None:
        self.ensure_one()
        company = record.company_id if "company_id" in record._fields else False
        self.env["complete.ai.field.log"].sudo().create(
            {
                "config_id": self.id,
                "company_id": (company or self.env.company).id,
                "user_id": self.env.uid,
                "res_model": record._name,
                "res_id": record.id,
                "status": status,
                "raw_output": raw_output,
                "error_message": error_message,
            }
        )

    def _generate_for_record(self, record, *, confirm_overwrite: bool = False) -> dict:
        """Generate and store the value for one record; returns a result dict.

        Expected failures (gateway error, unparseable answer, overwrite policy) are
        returned as status error/skipped, logged, and never raise.
        """
        self.ensure_one()
        record.check_access("read")
        record.check_access("write")
        self._check_permission()
        if not self._is_supported_record(record):
            raise UserError(_("This AI field configuration does not apply to the selected record."))
        if self.overwrite_mode == "fill_empty" and self._has_value(record):
            self._log(record, "skipped")
            return {"status": "skipped", "adopted": False, "message": ""}
        if self.overwrite_mode == "confirm" and not confirm_overwrite and self._has_value(record):
            return {
                "status": "skipped",
                "adopted": False,
                "message": _("Field already has a value."),
            }
        try:
            _system, user_content, _context = self._render_prompt(record)
            raw = self._call_gateway(
                [{"role": "system", "content": _system}, {"role": "user", "content": user_content}],
                record,
            )
            value = parse_value(record, self.field_name, raw)
        except (UserError, ValueError) as exc:
            self._log(record, "error", error_message=str(exc))
            self.sudo().write(
                {
                    "last_status": "error",
                    "last_error": str(exc),
                    "last_run_date": fields.Datetime.now(),
                }
            )
            return {"status": "error", "adopted": False, "message": str(exc)}
        record.write({self.field_name: value})
        self._log(record, "success", raw_output=raw)
        self.sudo().write(
            {
                "last_result": raw,
                "last_status": "success",
                "last_error": False,
                "last_run_date": fields.Datetime.now(),
                "run_count": self.run_count + 1,
            }
        )
        return {"status": "success", "adopted": True, "raw": raw, "value": value, "message": ""}

    def _generate_for_records(self, records, *, confirm_overwrite: bool = False) -> dict:
        """Generate for a recordset, honouring the overwrite policy per record."""
        self.ensure_one()
        summary = {"processed": 0, "updated": 0, "skipped": 0, "errors": []}
        if not records:
            return summary
        if not self._is_supported_record(records[0]):
            raise UserError(
                _("This AI field configuration does not apply to the selected records.")
            )
        for record in records:
            summary["processed"] += 1
            try:
                result = self._generate_for_record(record, confirm_overwrite=confirm_overwrite)
            except UserError as exc:
                summary["errors"].append({"id": record.id, "message": str(exc)})
                continue
            if result["status"] == "error":
                summary["errors"].append({"id": record.id, "message": result["message"]})
            elif result["status"] == "skipped":
                summary["skipped"] += 1
            elif result["adopted"]:
                summary["updated"] += 1
        return summary

    def _default_record(self, require: bool = False):
        self.ensure_one()
        ctx = self.env.context
        res_model = ctx.get("default_res_model") or ctx.get("active_model")
        res_id = ctx.get("default_res_id") or ctx.get("active_id")
        if res_model == self.model_name and res_id:
            record = self.env[res_model].browse(res_id).exists()
            if record:
                return record
        if require:
            raise UserError(_("Open this from a %s record.", self.model_label or self.model_name))
        return None

    def _form_action(self, record):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": record.display_name,
            "res_model": record._name,
            "res_id": record.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_generate_now(self, record=None):
        """Generate the value for one record (form button or server action)."""
        self.ensure_one()
        if record is None:
            record = self._default_record(require=True)
        self._generate_for_record(record, confirm_overwrite=True)
        return self._form_action(record)

    def action_open_generate(self, record=None):
        """Open the confirmation dialog when the overwrite policy asks for it."""
        self.ensure_one()
        if record is None:
            record = self._default_record(require=True)
        if self.overwrite_mode == "confirm" and self._has_value(record):
            wizard = (
                self.env["complete.ai.field.wizard"]
                .sudo()
                .create(
                    {
                        "config_id": self.id,
                        "res_model": record._name,
                        "res_id": record.id,
                        "overwrite": False,
                    }
                )
            )
            return {
                "type": "ir.actions.act_window",
                "name": _("Confirm AI Field Overwrite"),
                "res_model": "complete.ai.field.wizard",
                "res_id": wizard.id,
                "view_mode": "form",
                "target": "new",
            }
        self._generate_for_record(record, confirm_overwrite=True)
        return self._form_action(record)

    def action_open_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("AI Field Logs"),
            "res_model": "complete.ai.field.log",
            "view_mode": "list,form",
            "domain": [("config_id", "=", self.id)],
        }

    def action_open_run_wizard(self, record=None):
        """Open the batch run wizard for selected records or the current record."""
        self.ensure_one()
        ctx = self.env.context
        record_ids = []
        if record is not None:
            record_ids = [record.id]
        else:
            active_model = ctx.get("active_model")
            active_ids = ctx.get("active_ids") or []
            if active_model == self.model_name and active_ids:
                record_ids = list(active_ids)
            else:
                default_record = self._default_record()
                if default_record:
                    record_ids = [default_record.id]
        wizard = (
            self.env["complete.ai.field.wizard"]
            .sudo()
            .create(
                {
                    "config_id": self.id,
                    "res_model": self.model_name,
                    "res_id": record_ids[0] if len(record_ids) == 1 else 0,
                    "record_ids_text": ",".join(str(record_id) for record_id in record_ids),
                    "overwrite": self.overwrite_mode == "overwrite",
                }
            )
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Generate AI Field"),
            "res_model": "complete.ai.field.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }
