# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Declarative custom Odoo 20 application builder."""

from xml.sax.saxutils import escape as xml_escape

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from .addon_exporter import build_studio_app_zip, parse_selection_pairs, sanitize_slug

STUDIO_FIELD_TYPES = [
    ("char", "Text (Single Line)"),
    ("text", "Multiline Text"),
    ("html", "Rich Text (HTML)"),
    ("integer", "Integer"),
    ("float", "Decimal Number"),
    ("boolean", "Checkbox"),
    ("date", "Date"),
    ("datetime", "Date & Time"),
    ("selection", "Dropdown (Selection)"),
    ("many2one", "Relation (Many2one)"),
]


class CompleteStudioApp(models.Model):
    _name = "complete.studio.app"
    _description = "Studio Custom Application Blueprint"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(string="Application Name", required=True, tracking=True)
    technical_slug = fields.Char(
        string="Technical Slug",
        required=True,
        help="Lowercase identifier used to construct x_<slug> model name.",
    )
    model_technical_name = fields.Char(
        string="Model Name",
        compute="_compute_model_technical_name",
        store=True,
    )
    description = fields.Text(string="Purpose / Notes")
    use_chatter = fields.Boolean(string="Enable Chatter & Activities", default=True)
    menu_sequence = fields.Integer(string="Menu Sequence", default=70)
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("published", "Published"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    field_ids = fields.One2many(
        comodel_name="complete.studio.app.field",
        inverse_name="app_id",
        string="Custom Fields",
    )

    # Generated live Odoo metadata references (for clean updates & rollback)
    ir_model_id = fields.Many2one(comodel_name="ir.model", readonly=True, copy=False)
    list_view_id = fields.Many2one(comodel_name="ir.ui.view", readonly=True, copy=False)
    form_view_id = fields.Many2one(comodel_name="ir.ui.view", readonly=True, copy=False)
    search_view_id = fields.Many2one(comodel_name="ir.ui.view", readonly=True, copy=False)
    action_id = fields.Many2one(comodel_name="ir.actions.act_window", readonly=True, copy=False)
    menu_id = fields.Many2one(comodel_name="ir.ui.menu", readonly=True, copy=False)
    access_id = fields.Many2one(comodel_name="ir.access", readonly=True, copy=False)

    export_zip = fields.Binary(string="Exported Addon ZIP", readonly=True, copy=False)
    export_filename = fields.Char(readonly=True, copy=False)

    @api.depends("technical_slug")
    def _compute_model_technical_name(self):
        for app in self:
            app.model_technical_name = sanitize_slug(app.technical_slug, prefix="x_")

    def _build_generated_views(self) -> tuple[str, str, str]:
        self.ensure_one()
        title = xml_escape(self.name)
        list_fields = ['<field name="x_name" />']
        form_fields = ['<field name="x_name" />']
        search_fields = ['<field name="x_name" />']
        for fld in self.field_ids.sorted(key=lambda f: (f.sequence, f.id)):
            fname = xml_escape(fld.field_name)
            if fld.show_in_list:
                list_fields.append(f'<field name="{fname}" />')
            form_fields.append(f'<field name="{fname}" />')
            if fld.ttype in ("char", "selection", "many2one"):
                search_fields.append(f'<field name="{fname}" />')

        list_arch = f'<list string="{title}">' + "".join(list_fields) + "</list>"
        chatter = "<chatter/>" if self.use_chatter else ""
        form_arch = (
            f'<form string="{title}">'
            f"<sheet><group>{''.join(form_fields)}</group></sheet>"
            f"{chatter}"
            "</form>"
        )
        search_arch = f'<search string="{title}">' + "".join(search_fields) + "</search>"
        return list_arch, form_arch, search_arch

    def _sync_custom_fields(self, ir_model):
        self.ensure_one()
        IrField = self.env["ir.model.fields"].sudo()
        for fld in self.field_ids.sorted(key=lambda f: (f.sequence, f.id)):
            fname = fld.field_name
            vals = {
                "model_id": ir_model.id,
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
                            "Relation model '%s' does not exist for field '%s'.",
                            fld.relation_model,
                            fld.label,
                        )
                    )
                vals["relation"] = fld.relation_model
            existing = fld.ir_field_id or IrField.search(
                [("model_id", "=", ir_model.id), ("name", "=", fname)],
                limit=1,
            )
            if existing:
                write_vals = {
                    "field_description": fld.label,
                    "required": fld.required,
                    "help": fld.help_text or False,
                }
                existing.write(write_vals)
                fld.ir_field_id = existing.id
            else:
                created = IrField.create(vals)
                fld.ir_field_id = created.id

    def action_publish(self):
        """Create or update the live Odoo model, fields, views, menu, and permissions."""
        for app in self:
            IrModel = self.env["ir.model"].sudo()
            model_name = app.model_technical_name
            ir_model = app.ir_model_id
            if not ir_model:
                if IrModel.search([("model", "=", model_name)], limit=1):
                    raise UserError(
                        self.env._("Model '%s' already exists in the registry.", model_name)
                    )
                model_vals = {
                    "name": app.name,
                    "model": model_name,
                    "state": "manual",
                    "is_mail_thread": app.use_chatter,
                    "is_mail_activity": app.use_chatter,
                }
                ir_model = IrModel.create(model_vals)
                app.ir_model_id = ir_model.id
            else:
                ir_model.write({"name": app.name})

            app._sync_custom_fields(ir_model)

            # Access rights for internal users
            if not app.access_id:
                access = self.env["ir.access"].sudo().create(
                    {
                        "name": f"Studio {model_name} user",
                        "model_id": ir_model.id,
                        "group_id": self.env.ref("base.group_user").id,
                        "operation": "crud",
                    }
                )
                app.access_id = access.id

            # Views
            list_arch, form_arch, search_arch = app._build_generated_views()
            IrView = self.env["ir.ui.view"].sudo()
            if app.list_view_id:
                app.list_view_id.write({"arch": list_arch})
            else:
                app.list_view_id = IrView.create(
                    {
                        "name": f"studio.{model_name}.list",
                        "model": model_name,
                        "type": "list",
                        "arch": list_arch,
                    }
                ).id
            if app.form_view_id:
                app.form_view_id.write({"arch": form_arch})
            else:
                app.form_view_id = IrView.create(
                    {
                        "name": f"studio.{model_name}.form",
                        "model": model_name,
                        "type": "form",
                        "arch": form_arch,
                    }
                ).id
            if app.search_view_id:
                app.search_view_id.write({"arch": search_arch})
            else:
                app.search_view_id = IrView.create(
                    {
                        "name": f"studio.{model_name}.search",
                        "model": model_name,
                        "type": "search",
                        "arch": search_arch,
                    }
                ).id

            # Window action & Menu
            if not app.action_id:
                app.action_id = self.env["ir.actions.act_window"].sudo().create(
                    {
                        "name": app.name,
                        "res_model": model_name,
                        "view_mode": "list,form",
                    }
                ).id
            if not app.menu_id:
                app.menu_id = self.env["ir.ui.menu"].sudo().create(
                    {
                        "name": app.name,
                        "action": f"ir.actions.act_window,{app.action_id.id}",
                        "sequence": app.menu_sequence,
                    }
                ).id

            app.write({"state": "published"})
            app.message_post(
                body=self.env._("Published live Odoo model '%s'.", model_name)
            )
        return True

    def action_unpublish(self):
        """Cleanly remove generated menu, action, views, access, and custom model."""
        for app in self:
            if app.menu_id:
                app.menu_id.sudo().unlink()
            if app.action_id:
                app.action_id.sudo().unlink()
            for view_field in ("list_view_id", "form_view_id", "search_view_id"):
                view = app[view_field]
                if view:
                    view.sudo().unlink()
            if app.access_id:
                app.access_id.sudo().unlink()
            app.field_ids.write({"ir_field_id": False})
            if app.ir_model_id:
                app.ir_model_id.sudo().unlink()
            app.write({"state": "draft"})
        return True

    def action_export_addon_zip(self):
        """Export this blueprint as an installable Odoo 20 Python addon ZIP."""
        for app in self:
            filename, payload = build_studio_app_zip(app)
            app.write(
                {
                    "export_zip": BinaryBytes(payload, filename=filename),
                    "export_filename": filename,
                }
            )
        return True


class CompleteStudioAppField(models.Model):
    _name = "complete.studio.app.field"
    _description = "Studio Custom Application Field"
    _order = "sequence, id"

    app_id = fields.Many2one(
        comodel_name="complete.studio.app",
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
    show_in_list = fields.Boolean(string="Show in List", default=True)
    selection_options = fields.Char(
        string="Selection Choices",
        help="Comma-separated choices, e.g. 'draft:Draft, active:Active, closed:Closed'.",
    )
    relation_model = fields.Char(
        string="Related Model",
        help="Target Odoo model technical name for Many2one fields (e.g. res.partner).",
    )
    help_text = fields.Char(string="Help Tooltip")
    ir_field_id = fields.Many2one(comodel_name="ir.model.fields", readonly=True, copy=False)

    @api.depends("slug")
    def _compute_field_name(self):
        for fld in self:
            fld.field_name = sanitize_slug(fld.slug, prefix="x_")
