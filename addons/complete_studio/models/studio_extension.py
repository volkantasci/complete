# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Declarative field and inherited-view extension studio for existing Odoo models."""

from xml.sax.saxutils import escape as xml_escape

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .addon_exporter import parse_selection_pairs, sanitize_slug
from .studio_app import STUDIO_FIELD_TYPES


class CompleteStudioExtension(models.Model):
    _name = "complete.studio.extension"
    _description = "Studio Model & View Extension"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(string="Extension Name", required=True, tracking=True)
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    model_name = fields.Char(related="model_id.model", store=True, readonly=True)
    target_view_id = fields.Many2one(
        comodel_name="ir.ui.view",
        string="Base Form View",
        domain="[('model', '=', model_name), ('type', '=', 'form'), ('inherit_id', '=', False)]",
    )
    target_list_view_id = fields.Many2one(
        comodel_name="ir.ui.view",
        string="Base List View (Optional)",
        domain="[('model', '=', model_name), ('type', '=', 'list'), ('inherit_id', '=', False)]",
    )
    anchor_xpath = fields.Char(
        string="Form XPath Anchor",
        default="//sheet",
        required=True,
        help="XPath expression in Base Form View where custom fields will be placed.",
    )
    anchor_position = fields.Selection(
        selection=[
            ("inside", "Inside"),
            ("after", "After"),
            ("before", "Before"),
        ],
        default="inside",
        required=True,
    )
    section_title = fields.Char(
        string="Group / Section Label",
        default="Custom Fields",
        required=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("applied", "Applied"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    field_ids = fields.One2many(
        comodel_name="complete.studio.extension.field",
        inverse_name="extension_id",
        string="Added Fields",
    )
    generated_form_view_id = fields.Many2one(
        comodel_name="ir.ui.view",
        string="Generated Form Inheritance",
        readonly=True,
        copy=False,
    )
    generated_list_view_id = fields.Many2one(
        comodel_name="ir.ui.view",
        string="Generated List Inheritance",
        readonly=True,
        copy=False,
    )

    def _build_form_inherit_arch(self) -> str:
        self.ensure_one()
        field_tags = []
        for fld in self.field_ids.sorted(key=lambda f: (f.sequence, f.id)):
            fname = xml_escape(fld.field_name)
            attrs = [f'name="{fname}"']
            if fld.widget_name:
                attrs.append(f'widget="{xml_escape(fld.widget_name)}"')
            if fld.readonly_in_view:
                attrs.append('readonly="1"')
            field_tags.append(f"<field {' '.join(attrs)} />")
        xpath_expr = xml_escape(self.anchor_xpath)
        pos = xml_escape(self.anchor_position)
        sec_title = xml_escape(self.section_title)
        if self.anchor_xpath.strip().endswith("notebook"):
            inner = f'<page string="{sec_title}"><group>{"".join(field_tags)}</group></page>'
        else:
            inner = f'<group string="{sec_title}">{"".join(field_tags)}</group>'
        return f'<data><xpath expr="{xpath_expr}" position="{pos}">{inner}</xpath></data>'

    def _build_list_inherit_arch(self) -> str:
        self.ensure_one()
        cols = [
            f'<field name="{xml_escape(fld.field_name)}" optional="show" />'
            for fld in self.field_ids.sorted(key=lambda f: (f.sequence, f.id))
            if fld.show_in_list
        ]
        if not cols:
            return ""
        return f'<data><xpath expr="//list" position="inside">{"".join(cols)}</xpath></data>'

    def action_apply(self):
        """Create custom x_* fields on Target Model and apply inherited form/list views."""
        IrField = self.env["ir.model.fields"].sudo()
        IrView = self.env["ir.ui.view"].sudo()
        for ext in self:
            if not ext.field_ids:
                raise UserError(self.env._("Add at least one custom field before applying."))
            for fld in ext.field_ids.sorted(key=lambda f: (f.sequence, f.id)):
                fname = fld.field_name
                existing = fld.ir_field_id or IrField.search(
                    [("model_id", "=", ext.model_id.id), ("name", "=", fname)],
                    limit=1,
                )
                if existing:
                    existing.write(
                        {
                            "field_description": fld.label,
                            "required": fld.required,
                            "help": fld.help_text or False,
                        }
                    )
                    fld.ir_field_id = existing.id
                else:
                    vals = {
                        "model_id": ext.model_id.id,
                        "name": fname,
                        "field_description": fld.label,
                        "ttype": fld.ttype,
                        "required": fld.required,
                        "help": fld.help_text or False,
                        "state": "manual",
                    }
                    if fld.ttype == "selection":
                        pairs = parse_selection_pairs(fld.selection_options)
                        vals["selection_ids"] = [
                            Command.create({"value": k, "name": lbl, "sequence": idx * 10})
                            for idx, (k, lbl) in enumerate(pairs, 1)
                        ]
                    elif fld.ttype == "many2one":
                        if not fld.relation_model or fld.relation_model not in self.env:
                            raise ValidationError(
                                self.env._(
                                    "Relation model '%s' not found for field '%s'.",
                                    fld.relation_model,
                                    fld.label,
                                )
                            )
                        vals["relation"] = fld.relation_model
                    fld.ir_field_id = IrField.create(vals).id

            # Form view inheritance
            base_form = ext.target_view_id or IrView.search(
                [
                    ("model", "=", ext.model_name),
                    ("type", "=", "form"),
                    ("inherit_id", "=", False),
                ],
                order="priority asc, id asc",
                limit=1,
            )
            if base_form:
                ext.target_view_id = base_form.id
                arch = ext._build_form_inherit_arch()
                if ext.generated_form_view_id:
                    ext.generated_form_view_id.write({"arch": arch, "inherit_id": base_form.id})
                else:
                    ext.generated_form_view_id = IrView.create(
                        {
                            "name": f"studio.ext.{ext.id}.{ext.model_name}.form",
                            "model": ext.model_name,
                            "inherit_id": base_form.id,
                            "arch": arch,
                        }
                    ).id

            # Optional list view inheritance
            list_arch = ext._build_list_inherit_arch()
            if ext.target_list_view_id and list_arch:
                if ext.generated_list_view_id:
                    ext.generated_list_view_id.write(
                        {"arch": list_arch, "inherit_id": ext.target_list_view_id.id}
                    )
                else:
                    ext.generated_list_view_id = IrView.create(
                        {
                            "name": f"studio.ext.{ext.id}.{ext.model_name}.list",
                            "model": ext.model_name,
                            "inherit_id": ext.target_list_view_id.id,
                            "arch": list_arch,
                        }
                    ).id

            ext.write({"state": "applied"})
            ext.message_post(
                body=self.env._(
                    "Applied %(cnt)s custom field(s) to model '%(model)s'.",
                    cnt=len(ext.field_ids),
                    model=ext.model_name,
                )
            )
        return True

    def action_revert(self):
        """Remove generated view inheritances and custom manual fields."""
        for ext in self:
            if ext.generated_form_view_id:
                ext.generated_form_view_id.sudo().unlink()
            if ext.generated_list_view_id:
                ext.generated_list_view_id.sudo().unlink()
            for fld in ext.field_ids:
                if fld.ir_field_id and fld.ir_field_id.state == "manual":
                    ir_fld = fld.ir_field_id
                    fld.ir_field_id = False
                    ir_fld.sudo().unlink()
            ext.write({"state": "draft"})
        return True


class CompleteStudioExtensionField(models.Model):
    _name = "complete.studio.extension.field"
    _description = "Studio Extension Field"
    _order = "sequence, id"

    extension_id = fields.Many2one(
        comodel_name="complete.studio.extension",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    label = fields.Char(string="Field Label", required=True)
    slug = fields.Char(string="Technical Key", required=True)
    field_name = fields.Char(compute="_compute_field_name", store=True)
    ttype = fields.Selection(selection=STUDIO_FIELD_TYPES, default="char", required=True)
    required = fields.Boolean(default=False)
    readonly_in_view = fields.Boolean(string="Read-only in Form", default=False)
    show_in_list = fields.Boolean(string="Add to List View", default=False)
    widget_name = fields.Char(string="Widget")
    selection_options = fields.Char(string="Selection Choices")
    relation_model = fields.Char(string="Related Model")
    help_text = fields.Char(string="Help Tooltip")
    ir_field_id = fields.Many2one(comodel_name="ir.model.fields", readonly=True, copy=False)

    @api.depends("slug")
    def _compute_field_name(self):
        for fld in self:
            fld.field_name = sanitize_slug(fld.slug, prefix="x_")
