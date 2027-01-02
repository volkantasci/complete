# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Allow-listed model and its per-model field allow-list / tool switches."""

from __future__ import annotations

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Field names never exposed regardless of the allow-list.
SENSITIVE_FIELD_NAMES = frozenset(
    {"password", "new_password", "confirm_password", "signature", "api_key", "token"}
)


class CompleteAiMcpModel(models.Model):
    _name = "complete.ai.mcp.model"
    _description = "MCP Allowed Model"
    _order = "model_name, id"

    name = fields.Char(string="Label", compute="_compute_name", store=True)
    model_name = fields.Char(string="Model", required=True, index=True)
    active = fields.Boolean(default=True)
    allow_read = fields.Boolean(string="List / Search / Read", default=True)
    allow_create = fields.Boolean(string="Create", default=False)
    allow_update = fields.Boolean(string="Update", default=False)
    max_read_limit = fields.Integer(
        string="Max Records per Search",
        default=20,
        help="Upper bound on the number of records returned by a search (1-100).",
    )
    field_names = fields.Char(
        string="Allowed Fields",
        help=(
            "Comma separated technical field names exposed to MCP clients for this "
            "model. Leave empty to use the default non-sensitive scalar fields."
        ),
    )
    readable_field_names = fields.Char(
        string="Resolved Read Fields", compute="_compute_resolved_fields"
    )
    writable_field_names = fields.Char(
        string="Resolved Write Fields", compute="_compute_resolved_fields"
    )
    tool_names = fields.Char(string="Exposed Tools", compute="_compute_tool_names")

    @api.depends("model_name")
    def _compute_name(self):
        for record in self:
            model = record._get_model()
            record.name = model._description if model is not None else record.model_name

    def _get_model(self):
        self.ensure_one()
        model_name = (self.model_name or "").strip()
        if not model_name or model_name not in self.env:
            return None
        return self.env[model_name]

    @api.constrains("model_name", "field_names", "max_read_limit")
    def _check_model(self):
        for record in self:
            model_name = (record.model_name or "").strip()
            if not model_name or model_name not in self.env:
                raise ValidationError(_("Model %s does not exist.", model_name))
            if model_name.startswith("x_"):
                raise ValidationError(_("Custom models cannot be exposed through MCP."))
            if record.max_read_limit < 1 or record.max_read_limit > 100:
                raise ValidationError(_("Max Records per Search must be between 1 and 100."))
            for name in record._requested_field_names():
                if name not in self.env[model_name]._fields:
                    raise ValidationError(
                        _(
                            "Field %(field)s does not exist on model %(model)s.",
                            field=name,
                            model=model_name,
                        )
                    )

    def _requested_field_names(self) -> list[str]:
        self.ensure_one()
        raw = self.field_names or ""
        return [item.strip() for item in raw.replace("\n", ",").split(",") if item.strip()]

    def _resolved_fields(self) -> tuple[list[str], list[str]]:
        """Return (read_fields, write_fields) for this allow-list row.

        Read fields are the configured scalar fields (or a safe default set);
        write fields are the read fields that the model can also write and that
        are not system-controlled read-only fields.
        """
        self.ensure_one()
        model = self._get_model()
        if model is None:
            return [], []
        requested = self._requested_field_names()
        if not requested:
            requested = [
                name
                for name, field in model._fields.items()
                if field.type
                in {
                    "char",
                    "text",
                    "html",
                    "integer",
                    "float",
                    "monetary",
                    "boolean",
                    "date",
                    "datetime",
                    "selection",
                    "many2one",
                }
                and not (field.compute and not field.inverse)
                and not field.readonly
                and name not in {"active", "create_uid", "write_uid", "create_date", "write_date"}
            ]
        readable, writable = [], []
        for name in requested:
            field = model._fields.get(name)
            if not field or field.type in {
                "binary",
                "one2many",
                "many2many",
                "reference",
                "properties",
            }:
                continue
            if name in SENSITIVE_FIELD_NAMES:
                continue
            readable.append(name)
            if not field.readonly and name not in {
                "id",
                "active",
                "create_uid",
                "write_uid",
                "create_date",
                "write_date",
            }:
                if not field.compute or field.inverse:
                    writable.append(name)
        return readable, writable

    @api.depends("model_name", "field_names")
    def _compute_resolved_fields(self):
        for record in self:
            readable, writable = record._resolved_fields()
            record.readable_field_names = ", ".join(readable)
            record.writable_field_names = ", ".join(writable)

    @api.depends("model_name", "allow_read", "allow_create", "allow_update")
    def _compute_tool_names(self):
        for record in self:
            names = record._tool_names()
            record.tool_names = ", ".join(names)

    def _tool_names(self) -> list[str]:
        self.ensure_one()
        slug = (self.model_name or "").replace(".", "_")
        names = []
        if self.allow_read:
            names.append(f"search_{slug}")
            names.append(f"read_{slug}")
        if self.allow_create:
            names.append(f"create_{slug}")
        if self.allow_update:
            names.append(f"update_{slug}")
        return names
