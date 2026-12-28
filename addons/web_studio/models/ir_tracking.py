# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

PAPER_SIZES_MM = {
    "A0": (841.0, 1189.0),
    "A1": (594.0, 841.0),
    "A2": (420.0, 594.0),
    "A3": (297.0, 420.0),
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "A6": (105.0, 148.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "Tabloid": (279.4, 431.8),
}


class IrModuleModuleStudio(models.Model):
    _inherit = "ir.module.module"

    @api.model
    def get_studio_module(self):
        """Return (and lazily create) the virtual studio_customization module."""
        sudo_mod = self.sudo()
        mod = sudo_mod.search([("name", "=", "studio_customization")], limit=1)
        if not mod:
            mod = sudo_mod.create(
                {
                    "name": "studio_customization",
                    "shortdesc": "Studio Customizations",
                    "author": "Complete contributors",
                    "license": "AGPL-3",
                    "state": "installed",
                    "imported": True,
                    "application": False,
                }
            )
        elif mod.state != "installed":
            mod.write({"state": "installed", "imported": True})
        return mod


class IrModelDataStudio(models.Model):
    _inherit = "ir.model.data"

    studio = fields.Boolean(
        string="Studio Customization",
        default=False,
        help="Marks records created or modified through Studio.",
    )

    def _studio_export_xmlid(self):
        self.ensure_one()
        return f"{self.module}.{self.name}"


class IrModelFieldsStudio(models.Model):
    _name = "ir.model.fields"
    _inherit = ["ir.model.fields", "studio.mixin"]

    @api.constrains("name")
    def _check_studio_double_underscore(self):
        for rec in self:
            if rec.state == "manual" and "__" in (rec.name or ""):
                raise ValidationError(
                    _("Custom field names may not contain double underscores ('__').")
                )

    @api.depends("field_description", "model")
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get("studio"):
            for rec in self:
                if rec.model and rec.display_name and f"({rec.model})" not in rec.display_name:
                    rec.display_name = f"{rec.display_name} ({rec.model})"

    @api.model
    def _get_next_relation(self, model_a, model_b):
        base_a = re.sub(r"[^a-z0-9]+", "_", model_a.lower()).strip("_")[:20]
        base_b = re.sub(r"[^a-z0-9]+", "_", model_b.lower()).strip("_")[:20]
        candidate = f"x_{base_a}_{base_b}_rel"
        idx = 1
        while self.sudo().search_count([("relation_table", "=", candidate)]) > 0:
            idx += 1
            candidate = f"x_{base_a}_{base_b}_rel_{idx}"
        return candidate

    @api.model
    def _get_related_field(self, model_name, field_chain):
        chain = self._get_related_field_chain(model_name, field_chain)
        return chain[-1] if chain else None

    @api.model
    def _get_related_field_chain(self, model_name, field_chain):
        parts = [p.strip() for p in (field_chain or "").split(".") if p.strip()]
        if not parts or model_name not in self.env:
            return []
        cur_model = model_name
        resolved = []
        for part in parts:
            frec = self.sudo().search([("model", "=", cur_model), ("name", "=", part)], limit=1)
            if not frec:
                return []
            resolved.append(frec)
            cur_model = frec.relation or ""
        return resolved


class IrUiMenuStudio(models.Model):
    _name = "ir.ui.menu"
    _inherit = ["ir.ui.menu", "studio.mixin"]

    is_studio_configuration = fields.Boolean(
        string="Studio Configuration Menu",
        default=False,
        readonly=True,
    )

    def write(self, vals):
        ok = super().write(vals)
        if self.env.context.get("studio") and "name" in vals:
            for menu in self:
                if menu.action and menu.action._name == "ir.actions.act_window":
                    menu.action.with_context(studio=True).write({"name": vals["name"]})
        return ok

    @api.model
    def load_menus(self, debug):
        menus = super().load_menus(debug)
        if isinstance(menus, dict) and "root" in menus and isinstance(menus["root"], dict):
            menus["root"]["backgroundImage"] = bool(self.env.company.background_image)
        return menus

    @api.model
    def customize(self, to_move=None, to_delete=None):
        """Persist Studio Edit Menu hierarchy reorder/reparenting and archival."""
        if not self.env.is_system():
            raise ValidationError(_("Only System Administrators can edit application menus."))
        ctx_self = self.with_context(studio=True)
        for menu_id_raw, move_spec in (to_move or {}).items():
            menu = ctx_self.browse(int(menu_id_raw)).exists()
            if not menu:
                continue
            patch = {}
            if "parent_menu_id" in move_spec:
                patch["parent_id"] = move_spec["parent_menu_id"] or False
            if "sequence" in move_spec:
                patch["sequence"] = int(move_spec["sequence"])
            if patch:
                menu.write(patch)
        delete_ids = [int(mid) for mid in (to_delete or []) if mid]
        if delete_ids:
            menus_to_archive = ctx_self.browse(delete_ids).exists().filtered("parent_id")
            if menus_to_archive:
                menus_to_archive.write({"active": False})
        return True

    @api.model
    def _get_studio_configuration_menu(self, parent_menu):
        existing = self.sudo().search(
            [
                ("parent_id", "=", parent_menu.id),
                ("is_studio_configuration", "=", True),
            ],
            limit=1,
        )
        if existing:
            return existing
        return self.with_context(studio=True).create(
            {
                "name": _("Configuration"),
                "parent_id": parent_menu.id,
                "sequence": 100,
                "is_studio_configuration": True,
            }
        )


class ResCompanyStudio(models.Model):
    _inherit = "res.company"

    background_image = fields.Binary(
        string="Home Menu Background Image",
        attachment=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        default_model = self.env["ir.default"].sudo()
        studio_fields = (
            self.env["ir.model.fields"]
            .sudo()
            .search(
                [
                    ("state", "=", "manual"),
                    ("name", "in", ["x_studio_company_id", "x_studio_currency_id"]),
                ]
            )
        )
        for company in companies:
            for fld in studio_fields:
                if fld.name == "x_studio_company_id":
                    default_model.set(fld.model, fld.name, company.id, company_id=company.id)
                elif fld.name == "x_studio_currency_id" and company.currency_id:
                    default_model.set(
                        fld.model, fld.name, company.currency_id.id, company_id=company.id
                    )
        return companies


class IrActionsServerStudio(models.Model):
    _name = "ir.actions.server"
    _inherit = ["ir.actions.server", "studio.mixin"]

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("web_studio.auto_add_to_context"):
            for vals in vals_list:
                if vals.get("model_id") and not vals.get("binding_model_id"):
                    vals["binding_model_id"] = vals["model_id"]
        return super().create(vals_list)


class IrActionsReportStudio(models.Model):
    _name = "ir.actions.report"
    _inherit = ["ir.actions.report", "studio.mixin"]

    def copy_report_and_template(self):
        self.ensure_one()
        uid_suffix = uuid.uuid4().hex[:6]
        src_view = (
            self.env["ir.ui.view"]
            .sudo()
            ._get_template_view(self.report_name, raise_if_not_found=False)
        )
        new_report_name = f"{self.report_name}_copy_{uid_suffix}"
        if src_view:
            cloned_view = src_view.with_context(studio=True).copy_qweb_template(
                new_key=new_report_name
            )
            new_report_name = cloned_view.key
        new_report = self.with_context(studio=True).copy(
            {
                "name": _("%s (Copy)", self.name),
                "report_name": new_report_name,
            }
        )
        return new_report

    def _read_paper_format_measures(self):
        self.ensure_one()
        pf = self.get_paperformat()
        fmt = (pf.format or "A4") if pf else "A4"
        if fmt == "custom" and pf and pf.page_width and pf.page_height:
            w_mm, h_mm = float(pf.page_width), float(pf.page_height)
        else:
            w_mm, h_mm = PAPER_SIZES_MM.get(fmt, (210.0, 297.0))
        if pf and pf.orientation == "Landscape":
            w_mm, h_mm = h_mm, w_mm
        dpi = float(pf.dpi or 90) if pf else 90.0
        mm_to_px = dpi / 25.4
        return {
            "format": fmt,
            "orientation": (pf.orientation if pf else "Portrait") or "Portrait",
            "page_width_mm": w_mm,
            "page_height_mm": h_mm,
            "page_width_px": round(w_mm * mm_to_px),
            "page_height_px": round(h_mm * mm_to_px),
            "margin_top": float(pf.margin_top if pf else 40.0),
            "margin_bottom": float(pf.margin_bottom if pf else 28.0),
            "margin_left": float(pf.margin_left if pf else 7.0),
            "margin_right": float(pf.margin_right if pf else 7.0),
            "header_spacing": float(pf.header_spacing if pf else 35.0),
            "dpi": dpi,
        }


class IrQwebStudio(models.AbstractModel):
    _inherit = "ir.qweb"

    def _get_template_cache_keys(self):
        keys = list(super()._get_template_cache_keys())
        for extra in ("studio", "studio_report_editor"):
            if extra not in keys:
                keys.append(extra)
        return keys

    def _prepare_environment(self, values):
        ir_qweb = super()._prepare_environment(values)
        if self.env.context.get("studio_report_editor"):
            ir_qweb = ir_qweb.with_context(inherit_branding=True)
        return ir_qweb

    def _render(self, template, values=None, **options):
        if self.env.context.get("studio_report_editor"):
            return super(IrQwebStudio, self.with_context(inherit_branding=True))._render(
                template, values=values, **options
            )
        return super()._render(template, values=values, **options)

    def _get_bundles_to_pregenarate(self):
        js_bundles, css_bundles, bin_bundles = super()._get_bundles_to_pregenarate()
        js_bundles.add("web_studio.studio_assets")
        css_bundles.add("web_studio.studio_assets")
        return js_bundles, css_bundles, bin_bundles


class IrHttpStudio(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        info = super().session_info()
        if self.env.user and self.env.user._is_system():
            info["dbuuid"] = self.env["ir.config_parameter"].sudo().get_str("database.uuid", "")
            info["multi_lang"] = (
                self.env["res.lang"].sudo().search_count([("active", "=", True)]) > 1
            )
        return info


class MailThreadStudio(models.AbstractModel):
    _inherit = "mail.thread"

    def _mail_get_partner_fields(self, introspect_fields=False):
        field_names = list(super()._mail_get_partner_fields(introspect_fields=introspect_fields))
        if "x_studio_partner_id" in self._fields and "x_studio_partner_id" not in field_names:
            field_names.append("x_studio_partner_id")
        return field_names

    @api.model
    def _track_get_fields(self):
        if self.env.context.get("studio"):
            return super(MailThreadStudio, self.with_context(studio=False))._track_get_fields()
        return super()._track_get_fields()


class ResetViewArchWizardStudio(models.TransientModel):
    _inherit = "reset.view.arch.wizard"

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        if self.env.context.get("studio_report_diff") and defaults.get("view_id"):
            view = self.env["ir.ui.view"].sudo().browse(defaults["view_id"])
            backup_key = f"web_studio.__backup__.{view.key or view.id}"
            backup = (
                self.env["ir.ui.view"]
                .sudo()
                .with_context(active_test=False)
                .search([("key", "=", backup_key)], limit=1)
            )
            if backup:
                defaults["compare_view_id"] = backup.id
        return defaults


class BaseModuleUninstallStudio(models.TransientModel):
    _inherit = "base.module.uninstall"

    is_studio = fields.Boolean(compute="_compute_studio_impact")
    custom_views = fields.Integer(compute="_compute_studio_impact")
    custom_reports = fields.Integer(compute="_compute_studio_impact")
    custom_models = fields.Integer(compute="_compute_studio_impact")
    custom_fields = fields.Integer(compute="_compute_studio_impact")

    @api.depends("module_ids")
    def _compute_studio_impact(self):
        imd = self.env["ir.model.data"].sudo()
        for wiz in self:
            names = set(wiz._get_modules().mapped("name"))
            if "web_studio" in names or "studio_customization" in names:
                wiz.is_studio = True
                wiz.custom_views = imd.search_count(
                    [("studio", "=", True), ("model", "=", "ir.ui.view")]
                )
                wiz.custom_reports = imd.search_count(
                    [("studio", "=", True), ("model", "=", "ir.actions.report")]
                )
                wiz.custom_models = imd.search_count(
                    [("studio", "=", True), ("model", "=", "ir.model")]
                )
                wiz.custom_fields = imd.search_count(
                    [("studio", "=", True), ("model", "=", "ir.model.fields")]
                )
            else:
                wiz.is_studio = False
                wiz.custom_views = 0
                wiz.custom_reports = 0
                wiz.custom_models = 0
                wiz.custom_fields = 0


# ---- Studio tracking mixin extensions on remaining customizable metadata models ----


class IrAccessStudio(models.Model):
    _name = "ir.access"
    _inherit = ["ir.access", "studio.mixin"]


class IrActionsActWindowStudio(models.Model):
    _name = "ir.actions.act_window"
    _inherit = ["ir.actions.act_window", "studio.mixin"]


class IrActionsActWindowViewStudio(models.Model):
    _name = "ir.actions.act_window.view"
    _inherit = ["ir.actions.act_window.view", "studio.mixin"]


class IrDefaultStudio(models.Model):
    _name = "ir.default"
    _inherit = ["ir.default", "studio.mixin"]


class IrFiltersStudio(models.Model):
    _name = "ir.filters"
    _inherit = ["ir.filters", "studio.mixin"]


class BaseAutomationStudio(models.Model):
    _name = "base.automation"
    _inherit = ["base.automation", "studio.mixin"]


class MailTemplateStudio(models.Model):
    _name = "mail.template"
    _inherit = ["mail.template", "studio.mixin"]


class SmsTemplateStudio(models.Model):
    _name = "sms.template"
    _inherit = ["sms.template", "studio.mixin"]


class ResGroupsStudio(models.Model):
    _name = "res.groups"
    _inherit = ["res.groups", "studio.mixin"]


class ReportPaperformatStudio(models.Model):
    _name = "report.paperformat"
    _inherit = ["report.paperformat", "studio.mixin"]
