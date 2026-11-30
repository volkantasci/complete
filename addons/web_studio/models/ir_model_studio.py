# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
import uuid

from odoo import _, api, models
from odoo.exceptions import UserError


def _sanitize_model_slug(label):
    cleaned = re.sub(r"[^a-z0-9]+", "_", (label or "custom").lower()).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned)
    return (cleaned[:36] or "custom").strip("_") or "custom"


class IrModelStudio(models.Model):
    _name = "ir.model"
    _inherit = ["ir.model", "studio.mixin"]

    @api.model
    def _allocate_custom_model_name(self, base_label):
        slug = _sanitize_model_slug(base_label)
        candidate = f"x_{slug}"
        suffix = 2
        while self.sudo().search_count([("model", "=", candidate)]) > 0:
            candidate = f"x_{slug}_{suffix}"
            suffix += 1
        return candidate

    @api.model
    def _setup_access_rights(self, model_rec, multi_company=False):
        access_model = self.env["ir.access"].sudo().with_context(studio=True)
        group_system = self.env.ref("base.group_system")
        group_user = self.env.ref("base.group_user")
        access_model.create(
            [
                {
                    "name": f"{model_rec.model} system admin",
                    "model_id": model_rec.id,
                    "group_id": group_system.id,
                    "operation": "crud",
                },
                {
                    "name": f"{model_rec.model} internal user",
                    "model_id": model_rec.id,
                    "group_id": group_user.id,
                    "operation": "cru",
                },
            ]
        )
        if multi_company:
            mc_domain = (
                "['|', ('x_studio_company_id', '=', False), "
                "('x_studio_company_id', 'in', company_ids)]"
            )
            access_model.create(
                {
                    "name": f"{model_rec.model} multi-company restriction",
                    "model_id": model_rec.id,
                    "group_id": False,
                    "operation": "crud",
                    "domain": mc_domain,
                }
            )

    @api.model
    def _setup_one2many_lines(self, parent_model, base_slug, use_sequence=True):
        line_name = self._allocate_custom_model_name(f"{base_slug}_line")
        line_vals = {
            "name": _("%s Line", parent_model.name),
            "model": line_name,
            "state": "manual",
        }
        line_model = self.with_context(studio=True).create(line_vals)
        self._setup_access_rights(line_model)
        field_model = self.env["ir.model.fields"].with_context(studio=True)
        field_model.create(
            {
                "name": f"x_{base_slug}_id",
                "field_description": parent_model.name,
                "model_id": line_model.id,
                "ttype": "many2one",
                "relation": parent_model.model,
                "on_delete": "cascade",
                "state": "manual",
            }
        )
        if use_sequence:
            field_model.create(
                {
                    "name": "x_studio_sequence",
                    "field_description": _("Sequence"),
                    "model_id": line_model.id,
                    "ttype": "integer",
                    "state": "manual",
                }
            )
        o2m_field = field_model.create(
            {
                "name": f"x_{base_slug}_line_ids",
                "field_description": _("Lines"),
                "model_id": parent_model.id,
                "ttype": "one2many",
                "relation": line_model.model,
                "relation_field": f"x_{base_slug}_id",
                "state": "manual",
            }
        )
        return line_model, o2m_field

    @api.model
    def _quick_create_model(self, name, extra_fields=None):
        """Quickly create a minimal manual model with x_name and default access."""
        model_tech = self._allocate_custom_model_name(name)
        created = self.with_context(studio=True).create(
            {
                "name": name,
                "model": model_tech,
                "state": "manual",
            }
        )
        self._setup_access_rights(created)
        field_model = self.env["ir.model.fields"].with_context(studio=True)
        for fspec in extra_fields or []:
            vals = dict(fspec, model_id=created.id, state="manual")
            field_model.create(vals)
        return created

    @api.model
    def studio_model_create(self, name, options=None):
        """Create a Studio custom model with up to 14 configured features (R2).

        Returns ``(model_record, extra_config_models)`` where ``extra_config_models``
        is a list of ``(label, ir.model)`` tuples (stages, tags) that receive
        Configuration submenus under the owning app.
        """
        if not self.env.is_system():
            raise UserError(_("Only System Administrators can create Studio models."))
        opts = {
            "use_mail": True,
            "use_active": True,
            "use_sequence": True,
        }
        if isinstance(options, dict):
            opts.update(options)
        elif isinstance(options, (list, tuple, set)):
            opts = {key: True for key in options}

        slug = _sanitize_model_slug(name)
        model_tech = self._allocate_custom_model_name(name)
        model_vals = {
            "name": name,
            "model": model_tech,
            "state": "manual",
            "is_mail_thread": bool(opts.get("use_mail")),
            "is_mail_activity": bool(opts.get("use_mail")),
        }

        new_model = self.with_context(studio=True).create(model_vals)
        field_model = self.env["ir.model.fields"].with_context(studio=True)
        default_model = self.env["ir.default"].sudo().with_context(studio=True)
        extra_config = []

        # Ensure x_name has translated description "Description"
        x_name_fld = field_model.sudo().search(
            [("model_id", "=", new_model.id), ("name", "=", "x_name")], limit=1
        )
        if x_name_fld:
            x_name_fld.with_context(studio=True).write(
                {
                    "field_description": _("Description"),
                    "required": True,
                    "translate": "standard",
                    "tracking": 1 if opts.get("use_mail") else 0,
                }
            )

        if opts.get("use_active"):
            field_model.create(
                {
                    "name": "x_active",
                    "field_description": _("Active"),
                    "model_id": new_model.id,
                    "ttype": "boolean",
                    "state": "manual",
                }
            )
            default_model.set(new_model.model, "x_active", True)

        if opts.get("use_sequence"):
            field_model.create(
                {
                    "name": "x_studio_sequence",
                    "field_description": _("Sequence"),
                    "model_id": new_model.id,
                    "ttype": "integer",
                    "state": "manual",
                }
            )
            new_model.with_context(studio=True).write({"order": "x_studio_sequence asc, id asc"})
            default_model.set(new_model.model, "x_studio_sequence", 10)

        if opts.get("use_responsible"):
            field_model.create(
                {
                    "name": "x_studio_user_id",
                    "field_description": _("Responsible"),
                    "model_id": new_model.id,
                    "ttype": "many2one",
                    "relation": "res.users",
                    "domain": "[('share', '=', False)]",
                    "tracking": 2 if opts.get("use_mail") else 0,
                    "state": "manual",
                }
            )

        if opts.get("use_partner"):
            field_model.create(
                {
                    "name": "x_studio_partner_id",
                    "field_description": _("Contact"),
                    "model_id": new_model.id,
                    "ttype": "many2one",
                    "relation": "res.partner",
                    "tracking": 3 if opts.get("use_mail") else 0,
                    "state": "manual",
                }
            )
            field_model.create(
                {
                    "name": "x_studio_partner_phone",
                    "field_description": _("Phone"),
                    "model_id": new_model.id,
                    "ttype": "char",
                    "related": "x_studio_partner_id.phone",
                    "readonly": True,
                    "store": False,
                    "state": "manual",
                }
            )
            field_model.create(
                {
                    "name": "x_studio_partner_email",
                    "field_description": _("Email"),
                    "model_id": new_model.id,
                    "ttype": "char",
                    "related": "x_studio_partner_id.email",
                    "readonly": True,
                    "store": False,
                    "state": "manual",
                }
            )

        if opts.get("use_company"):
            field_model.create(
                {
                    "name": "x_studio_company_id",
                    "field_description": _("Company"),
                    "model_id": new_model.id,
                    "ttype": "many2one",
                    "relation": "res.company",
                    "state": "manual",
                }
            )
            for comp in self.env["res.company"].sudo().search([]):
                default_model.set(
                    new_model.model, "x_studio_company_id", comp.id, company_id=comp.id
                )

        if opts.get("use_notes"):
            field_model.create(
                {
                    "name": "x_studio_notes",
                    "field_description": _("Notes"),
                    "model_id": new_model.id,
                    "ttype": "html",
                    "state": "manual",
                }
            )

        if opts.get("use_date"):
            field_model.create(
                {
                    "name": "x_studio_date",
                    "field_description": _("Date"),
                    "model_id": new_model.id,
                    "ttype": "date",
                    "state": "manual",
                }
            )

        if opts.get("use_double_dates"):
            field_model.create(
                {
                    "name": "x_studio_date_start",
                    "field_description": _("Start Date"),
                    "model_id": new_model.id,
                    "ttype": "datetime",
                    "state": "manual",
                }
            )
            field_model.create(
                {
                    "name": "x_studio_date_stop",
                    "field_description": _("End Date"),
                    "model_id": new_model.id,
                    "ttype": "datetime",
                    "state": "manual",
                }
            )

        if opts.get("use_value"):
            field_model.create(
                {
                    "name": "x_studio_currency_id",
                    "field_description": _("Currency"),
                    "model_id": new_model.id,
                    "ttype": "many2one",
                    "relation": "res.currency",
                    "state": "manual",
                }
            )
            for comp in self.env["res.company"].sudo().search([]):
                if comp.currency_id:
                    default_model.set(
                        new_model.model,
                        "x_studio_currency_id",
                        comp.currency_id.id,
                        company_id=comp.id,
                    )
            field_model.create(
                {
                    "name": "x_studio_value",
                    "field_description": _("Monetary Value"),
                    "model_id": new_model.id,
                    "ttype": "monetary",
                    "currency_field": "x_studio_currency_id",
                    "state": "manual",
                }
            )

        if opts.get("use_image"):
            field_model.create(
                {
                    "name": "x_studio_image",
                    "field_description": _("Image"),
                    "model_id": new_model.id,
                    "ttype": "binary",
                    "state": "manual",
                }
            )

        o2m_line_field = None
        if opts.get("lines"):
            _line_model, o2m_line_field = self._setup_one2many_lines(
                new_model, slug, use_sequence=bool(opts.get("use_sequence"))
            )

        if opts.get("use_stages"):
            stage_model = self._quick_create_model(
                _("%s Stage", name),
                extra_fields=[
                    {
                        "name": "x_studio_sequence",
                        "field_description": _("Sequence"),
                        "ttype": "integer",
                    },
                    {
                        "name": "x_studio_fold",
                        "field_description": _("Folded in Kanban"),
                        "ttype": "boolean",
                    },
                ],
            )
            stage_env = self.env[stage_model.model].sudo().with_context(studio=True)
            stage_new = stage_env.create({"x_name": _("New"), "x_studio_sequence": 1})
            stage_env.create({"x_name": _("In Progress"), "x_studio_sequence": 2})
            stage_env.create({"x_name": _("Done"), "x_studio_sequence": 3, "x_studio_fold": True})

            field_model.create(
                {
                    "name": "x_studio_stage_id",
                    "field_description": _("Stage"),
                    "model_id": new_model.id,
                    "ttype": "many2one",
                    "relation": stage_model.model,
                    "on_delete": "restrict",
                    "required": True,
                    "group_expand": True,
                    "tracking": 4 if opts.get("use_mail") else 0,
                    "state": "manual",
                }
            )
            default_model.set(new_model.model, "x_studio_stage_id", stage_new.id)
            field_model.create(
                {
                    "name": "x_studio_priority",
                    "field_description": _("Priority"),
                    "model_id": new_model.id,
                    "ttype": "selection",
                    "selection": "[('0', 'Normal'), ('1', 'High')]",
                    "state": "manual",
                }
            )
            field_model.create(
                {
                    "name": "x_studio_color",
                    "field_description": _("Color"),
                    "model_id": new_model.id,
                    "ttype": "integer",
                    "state": "manual",
                }
            )
            kanban_states = (
                "[('normal', 'In Progress'), ('done', 'Ready'), ('blocked', 'Blocked')]"
            )
            field_model.create(
                {
                    "name": "x_studio_kanban_state",
                    "field_description": _("Kanban State"),
                    "model_id": new_model.id,
                    "ttype": "selection",
                    "selection": kanban_states,
                    "state": "manual",
                }
            )
            default_model.set(new_model.model, "x_studio_kanban_state", "normal")
            extra_config.append((_("%s Stages", name), stage_model))

        if opts.get("use_tags"):
            tag_model = self._quick_create_model(
                _("%s Tag", name),
                extra_fields=[
                    {
                        "name": "x_studio_color",
                        "field_description": _("Color"),
                        "ttype": "integer",
                    }
                ],
            )
            rel_table = field_model._get_next_relation(new_model.model, tag_model.model)
            field_model.create(
                {
                    "name": "x_studio_tag_ids",
                    "field_description": _("Tags"),
                    "model_id": new_model.id,
                    "ttype": "many2many",
                    "relation": tag_model.model,
                    "relation_table": rel_table,
                    "state": "manual",
                }
            )
            extra_config.append((_("%s Tags", name), tag_model))

        self._setup_access_rights(new_model, multi_company=bool(opts.get("use_company")))
        self._create_default_views_for_model(new_model, opts, o2m_line_field=o2m_line_field)
        return new_model, extra_config

    @api.model
    def _get_default_view(self, model_rec, view_type, opts=None, o2m_line_field=None):
        opts = opts or {}
        if view_type == "form":
            header = ""
            if opts.get("use_stages"):
                header = (
                    "<header>"
                    '<field name="x_studio_stage_id" widget="statusbar" '
                    "options=\"{'clickable': '1'}\"/>"
                    "</header>"
                )
            ribbon = ""
            if opts.get("use_active"):
                ribbon = (
                    '<widget name="web_ribbon" title="Archived" bg_color="text-bg-danger" '
                    'invisible="x_active"/>'
                )
            avatar = (
                '<field name="x_studio_image" widget="image" class="oe_avatar"/>'
                if opts.get("use_image")
                else ""
            )
            left_fields = []
            right_fields = []
            if opts.get("use_partner"):
                left_fields.extend(
                    [
                        '<field name="x_studio_partner_id"/>',
                        '<field name="x_studio_partner_phone" widget="phone"/>',
                        '<field name="x_studio_partner_email" widget="email"/>',
                    ]
                )
            if opts.get("use_date"):
                left_fields.append('<field name="x_studio_date"/>')
            if opts.get("use_double_dates"):
                left_fields.append(
                    '<field name="x_studio_date_start" widget="daterange" '
                    "options=\"{'end_date_field': 'x_studio_date_stop'}\"/>"
                )
            if opts.get("use_responsible"):
                right_fields.append(
                    '<field name="x_studio_user_id" widget="many2one_avatar_user"/>'
                )
            if opts.get("use_value"):
                right_fields.append('<field name="x_studio_currency_id" invisible="1"/>')
                right_fields.append('<field name="x_studio_value" widget="monetary"/>')
            if opts.get("use_tags"):
                right_fields.append(
                    '<field name="x_studio_tag_ids" widget="many2many_tags" '
                    "options=\"{'color_field': 'x_studio_color'}\"/>"
                )
            if opts.get("use_company"):
                right_fields.append(
                    '<field name="x_studio_company_id" groups="base.group_multi_company"/>'
                )
            if opts.get("use_active"):
                right_fields.append('<field name="x_active" invisible="1"/>')

            notes_block = (
                '<group><field name="x_studio_notes" placeholder="Add notes..."/></group>'
                if opts.get("use_notes")
                else ""
            )
            lines_block = ""
            if o2m_line_field:
                seq_col = (
                    '<field name="x_studio_sequence" widget="handle"/>'
                    if opts.get("use_sequence")
                    else ""
                )
                lines_block = (
                    f'<notebook><page string="Details" name="studio_details">'
                    f'<field name="{o2m_line_field.name}">'
                    f'<list editable="bottom">{seq_col}<field name="x_name"/></list>'
                    f"</field></page></notebook>"
                )
            chatter = "<chatter/>" if opts.get("use_mail") else ""
            return (
                f"<form>{header}<sheet>{ribbon}{avatar}"
                f'<div class="oe_title"><h1><field name="x_name" required="1" '
                f'placeholder="Name..."/></h1></div>'
                f"<group><group>{''.join(left_fields)}</group>"
                f"<group>{''.join(right_fields)}</group></group>"
                f"{notes_block}{lines_block}</sheet>{chatter}</form>"
            )

        if view_type == "list":
            cols = []
            if opts.get("use_sequence"):
                cols.append('<field name="x_studio_sequence" widget="handle"/>')
            cols.append('<field name="x_name"/>')
            if opts.get("use_partner"):
                cols.append('<field name="x_studio_partner_id"/>')
            if opts.get("use_responsible"):
                cols.append('<field name="x_studio_user_id" widget="many2one_avatar_user"/>')
            if opts.get("use_date"):
                cols.append('<field name="x_studio_date"/>')
            if opts.get("use_value"):
                cols.append('<field name="x_studio_currency_id" column_invisible="1"/>')
                cols.append('<field name="x_studio_value" sum="Total"/>')
            if opts.get("use_tags"):
                cols.append(
                    '<field name="x_studio_tag_ids" widget="many2many_tags" '
                    "options=\"{'color_field': 'x_studio_color'}\"/>"
                )
            if opts.get("use_stages"):
                cols.append('<field name="x_studio_stage_id"/>')
            if opts.get("use_company"):
                cols.append(
                    '<field name="x_studio_company_id" '
                    'groups="base.group_multi_company" optional="show"/>'
                )
            return f"<list>{''.join(cols)}</list>"

        if view_type == "kanban":
            attrs = ' default_group_by="x_studio_stage_id"' if opts.get("use_stages") else ""
            aside = (
                '<aside><field name="x_studio_image" widget="image"/></aside>'
                if opts.get("use_image")
                else ""
            )
            tags = (
                '<field name="x_studio_tag_ids" widget="many2many_tags" '
                "options=\"{'color_field': 'x_studio_color'}\"/>"
                if opts.get("use_tags")
                else ""
            )
            resp = (
                '<field name="x_studio_user_id" widget="many2one_avatar_user"/>'
                if opts.get("use_responsible")
                else ""
            )
            prio = (
                '<field name="x_studio_priority" widget="priority"/>'
                if opts.get("use_stages")
                else ""
            )
            val = (
                '<field name="x_studio_value" widget="monetary"/>' if opts.get("use_value") else ""
            )
            pbar = (
                '<progressbar field="x_studio_kanban_state" '
                'colors=\'{"done": "success", "blocked": "danger", "normal": "200"}\''
                + (' sum_field="x_studio_value"' if opts.get("use_value") else "")
                + "/>"
                if opts.get("use_stages")
                else ""
            )
            return (
                f'<kanban{attrs}>{pbar}<templates><t t-name="card">'
                f"{aside}<main>"
                f'<field name="x_name" class="fw-bold fs-5"/>'
                f"{tags}{val}"
                f'<footer class="d-flex justify-content-between align-items-center mt-2">'
                f"<div>{prio}</div><div>{resp}</div></footer>"
                f"</main></t></templates></kanban>"
            )

        if view_type == "search":
            parts = ['<field name="x_name"/>']
            if opts.get("use_partner"):
                parts.append('<field name="x_studio_partner_id"/>')
            if opts.get("use_responsible"):
                parts.append(
                    '<filter string="My Records" name="my_records" '
                    "domain=\"[('x_studio_user_id', '=', uid)]\"/>"
                )
            if opts.get("use_active"):
                parts.append(
                    '<filter string="Archived" name="archived" '
                    "domain=\"[('x_active', '=', False)]\"/>"
                )
            if opts.get("use_date"):
                parts.append('<filter string="Date" name="filter_date" date="x_studio_date"/>')
            if opts.get("use_double_dates"):
                parts.append(
                    '<filter string="Start Date" name="filter_start" date="x_studio_date_start"/>'
                )
            group_items = []
            if opts.get("use_responsible"):
                group_items.append(
                    '<filter string="Responsible" name="group_user" '
                    "context=\"{'group_by': 'x_studio_user_id'}\"/>"
                )
            if opts.get("use_partner"):
                group_items.append(
                    '<filter string="Contact" name="group_partner" '
                    "context=\"{'group_by': 'x_studio_partner_id'}\"/>"
                )
            if opts.get("use_stages"):
                group_items.append(
                    '<filter string="Stage" name="group_stage" '
                    "context=\"{'group_by': 'x_studio_stage_id'}\"/>"
                )
            if group_items:
                parts.append(f"<group>{''.join(group_items)}</group>")
            return f"<search>{''.join(parts)}</search>"

        if view_type == "calendar":
            return '<calendar date_start="x_studio_date"><field name="x_name"/></calendar>'
        if view_type == "gantt":
            return '<gantt date_start="x_studio_date_start" date_stop="x_studio_date_stop"/>'
        if view_type == "pivot":
            return '<pivot><field name="x_studio_value" type="measure"/></pivot>'
        if view_type == "graph":
            return '<graph><field name="x_studio_value" type="measure"/></graph>'
        if view_type == "map":
            return '<map res_partner="x_studio_partner_id"><field name="x_name"/></map>'
        return None

    @api.model
    def _create_default_views_for_model(self, model_rec, opts, o2m_line_field=None):
        view_model = self.env["ir.ui.view"].with_context(studio=True)
        types = ["form", "list", "search"]
        if opts.get("use_stages"):
            types.append("kanban")
        if opts.get("use_date"):
            types.append("calendar")
        if opts.get("use_double_dates"):
            types.append("gantt")
        if opts.get("use_value"):
            types.extend(["pivot", "graph"])
        if opts.get("use_partner"):
            types.append("map")

        created = []
        for vtype in types:
            arch = self._get_default_view(
                model_rec, vtype, opts=opts, o2m_line_field=o2m_line_field
            )
            if arch:
                created.append(
                    view_model.create(
                        {
                            "name": f"Default {vtype} view for {model_rec.model}",
                            "model": model_rec.model,
                            "type": vtype,
                            "arch": arch,
                        }
                    )
                )
        return created

    @api.model
    def _create_default_action(self, model_rec, name=None, options=None):
        opts = options or {}
        modes = ["list", "form"]
        if opts.get("use_stages"):
            modes.insert(0, "kanban")
        if opts.get("use_date"):
            modes.append("calendar")
        if opts.get("use_double_dates"):
            modes.append("gantt")
        if opts.get("use_value"):
            modes.extend(["pivot", "graph"])
        if opts.get("use_partner"):
            modes.append("map")
        return (
            self.env["ir.actions.act_window"]
            .with_context(studio=True)
            .create(
                {
                    "name": name or model_rec.name,
                    "res_model": model_rec.model,
                    "view_mode": ",".join(modes),
                    "help": (
                        f"<p class='o_view_nocontent_smiling_face'>"
                        f"{_('Create your first %s record.', name or model_rec.name)}"
                        f"</p>"
                    ),
                }
            )
        )

    @api.model
    def studio_model_infos(self, model_name):
        rec = self.sudo().search([("model", "=", model_name)], limit=1)
        if not rec:
            return {}
        return {
            "id": rec.id,
            "name": rec.name,
            "model": rec.model,
            "state": rec.state,
            "transient": rec.transient,
            "is_mail_thread": rec.is_mail_thread,
            "is_mail_activity": rec.is_mail_activity,
            "count": self.env[model_name].sudo().search_count([])
            if model_name in self.env and not getattr(self.env[model_name], "_abstract", False)
            else 0,
            "studio_uid": uuid.uuid4().hex[:8],
        }
