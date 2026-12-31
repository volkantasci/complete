# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import re
import uuid

from lxml import etree
from odoo import _, http
from odoo.addons.web_studio.models.ir_ui_view_studio import _append_merged_xpath
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.tools.safe_eval import safe_eval


def _action_with_views(action):
    """Ensure a transient act_window dict carries the ``views`` list the web
    action service expects (``_preprocessAction`` runs ``action.views.map``)."""
    if action.get("type") == "ir.actions.act_window" and "views" not in action:
        view_mode = action.get("view_mode") or "list,form"
        action["views"] = [(False, v) for v in view_mode.split(",") if v]
    return action


def _require_studio_admin():
    if not request.env.is_system():
        raise AccessError(_("Only System Administrators may perform Studio customizations."))


def _sanitize_field_slug(label):
    slug = re.sub(r"[^a-z0-9]+", "_", (label or "field").lower()).strip("_")
    slug = re.sub(r"_+", "_", slug)
    return (slug[:32] or "field").strip("_") or "field"


def _ensure_studio_extension_view(env, base_view):
    """Return or create the high-priority Studio extension view for ``base_view``."""
    primary = base_view._get_closest_primary_view()
    studio_name = f"Odoo Studio: {primary.name or primary.model} customization"
    existing = primary._find_studio_extension_views()[:1]
    if existing:
        return existing
    return (
        env["ir.ui.view"]
        .with_context(studio=True)
        .create(
            {
                "name": studio_name,
                "key": f"web_studio.extension_{primary.id}",
                "type": primary.type,
                "model": primary.model,
                "inherit_id": primary.id,
                "mode": "extension",
                "priority": 99,
                "arch": "<data/>",
            }
        )
    )


def _studio_response_payload(env, model_name, view_id, view_type):
    if not model_name or model_name not in env:
        return {}
    studio_env = env[model_name].with_context(studio=True, no_address_format=True)
    res = studio_env.get_views([(view_id or False, view_type)], options={"load_filters": True})
    base_view = env["ir.ui.view"].sudo().browse(view_id) if view_id else env["ir.ui.view"]
    studio_view = (
        base_view._find_studio_extension_views()[:1] if base_view.exists() else env["ir.ui.view"]
    )
    return {
        "views": res.get("views", {}),
        "models": res.get("models", {}),
        "studio_view_id": studio_view.id or False,
        "studio_view_arch": studio_view.arch_db or "<data/>",
    }


class WebStudioController(http.Controller):
    @http.route("/web_studio/get_studio_action", type="jsonrpc", auth="user")
    def get_studio_action(self, action_name, model, view_id=None, view_type=None):
        _require_studio_admin()
        env = request.env
        model_rec = env["ir.model"].sudo().search([("model", "=", model)], limit=1)
        if not model_rec:
            raise UserError(_("Model '%s' could not be found.", model))

        if action_name == "reports":
            return _action_with_views(
                {
                    "type": "ir.actions.act_window",
                    "name": _("Reports"),
                    "res_model": "ir.actions.report",
                    "view_mode": "kanban,form",
                    "domain": [
                        ("model", "=", model),
                        ("report_type", "in", ["qweb-pdf", "qweb-html"]),
                    ],
                    "context": {"default_model": model, "default_model_id": model_rec.id},
                }
            )
        if action_name == "automations":
            return _action_with_views(
                {
                    "type": "ir.actions.act_window",
                    "name": _("Automation Rules"),
                    "res_model": "base.automation",
                    "view_mode": "list,form",
                    "domain": [("model_id", "=", model_rec.id)],
                    "context": {
                        "default_model_id": model_rec.id,
                        "active_test": False,
                    },
                }
            )
        if action_name == "webhooks":
            return _action_with_views(
                {
                    "type": "ir.actions.act_window",
                    "name": _("Webhooks"),
                    "res_model": "base.automation",
                    "view_mode": "list,form",
                    "domain": [
                        ("model_id", "=", model_rec.id),
                        ("trigger", "=", "on_webhook"),
                    ],
                    "context": {
                        "default_model_id": model_rec.id,
                        "default_trigger": "on_webhook",
                        "active_test": False,
                    },
                }
            )
        if action_name == "actions_server":
            return _action_with_views(
                {
                    "type": "ir.actions.act_window",
                    "name": _("Server Actions"),
                    "res_model": "ir.actions.server",
                    "view_mode": "list,form",
                    "domain": [("model_id", "=", model_rec.id)],
                    "context": {
                        "default_model_id": model_rec.id,
                        "web_studio.auto_add_to_context": True,
                    },
                }
            )
        if action_name == "access":
            return _action_with_views(
                {
                    "type": "ir.actions.act_window",
                    "name": _("Access Control"),
                    "res_model": "ir.access",
                    "view_mode": "list,form",
                    "domain": [("model_id", "=", model_rec.id)],
                    "context": {"default_model_id": model_rec.id},
                }
            )
        if action_name == "filters":
            return _action_with_views(
                {
                    "type": "ir.actions.act_window",
                    "name": _("Filter Rules"),
                    "res_model": "ir.filters",
                    "view_mode": "list,form",
                    "domain": [("model_id", "=", model)],
                    "context": {"default_model_id": model},
                }
            )
        raise UserError(_("Unknown Studio section '%s'.", action_name))

    @http.route("/web_studio/create_new_app", type="jsonrpc", auth="user")
    def create_new_app(
        self,
        app_name,
        menu_name,
        model_choice="new",
        model_id=False,
        model_options=None,
        icon=None,
        context=None,
    ):
        _require_studio_admin()
        env = request.env
        ir_model = env["ir.model"]
        menu_model = env["ir.ui.menu"].with_context(studio=True)

        extra_config = []
        if model_choice == "existing" and model_id:
            target_model = ir_model.sudo().browse(int(model_id)).exists()
            if not target_model:
                raise UserError(_("Selected model was not found."))
            action = ir_model._create_default_action(target_model, name=menu_name, options={})
        else:
            target_model, extra_config = ir_model.studio_model_create(
                menu_name or app_name, options=model_options
            )
            action = ir_model._create_default_action(
                target_model, name=menu_name or app_name, options=model_options
            )

        menu_vals = {
            "name": app_name,
            "sequence": 100,
            "action": f"ir.actions.act_window,{action.id}",
        }
        self._apply_icon_vals(menu_vals, icon)
        root_menu = menu_model.create(menu_vals)

        first_menu = menu_model.create(
            {
                "name": menu_name or app_name,
                "parent_id": root_menu.id,
                "sequence": 10,
                "action": f"ir.actions.act_window,{action.id}",
            }
        )

        if extra_config:
            cfg_menu = env["ir.ui.menu"]._get_studio_configuration_menu(root_menu)
            seq = 10
            for cfg_label, cfg_model in extra_config:
                cfg_action = (
                    env["ir.actions.act_window"]
                    .with_context(studio=True)
                    .create(
                        {
                            "name": cfg_label,
                            "res_model": cfg_model.model,
                            "view_mode": "list,form",
                        }
                    )
                )
                menu_model.create(
                    {
                        "name": cfg_label,
                        "parent_id": cfg_menu.id,
                        "sequence": seq,
                        "action": f"ir.actions.act_window,{cfg_action.id}",
                    }
                )
                seq += 10

        return {
            "menu_id": root_menu.id,
            "first_menu_id": first_menu.id,
            "action_id": action.id,
            "model": target_model.model,
        }

    def _apply_icon_vals(self, vals, icon):
        if not icon:
            return
        if isinstance(icon, list) and len(icon) == 3:
            # [glyph, color, background]
            vals["web_icon"] = ",".join(str(x) for x in icon)
            vals["web_icon_data"] = False
        elif isinstance(icon, dict):
            if icon.get("uploaded_attachment_id"):
                att = (
                    request.env["ir.attachment"].sudo().browse(int(icon["uploaded_attachment_id"]))
                )
                if att.exists() and att.raw:
                    vals["web_icon_data"] = base64.b64encode(att.raw)
                    vals["web_icon"] = False
            elif icon.get("web_icon_data"):
                vals["web_icon_data"] = icon["web_icon_data"]
                vals["web_icon"] = False
            elif icon.get("icon_class") and icon.get("color") and icon.get("background_color"):
                vals["web_icon"] = (
                    f"{icon['icon_class']},{icon['color']},{icon['background_color']}"
                )
                vals["web_icon_data"] = False
        elif isinstance(icon, str):
            vals["web_icon"] = icon

    @http.route("/web_studio/create_new_menu", type="jsonrpc", auth="user")
    def create_new_menu(
        self,
        menu_name,
        parent_menu_id,
        model_choice="new",
        model_id=False,
        model_options=None,
        context=None,
    ):
        _require_studio_admin()
        env = request.env
        ir_model = env["ir.model"]
        menu_model = env["ir.ui.menu"].with_context(studio=True)

        action_id = False
        action_ref = False
        extra_config = []
        if model_choice == "parent":
            pass
        elif model_choice == "existing" and model_id:
            target_model = ir_model.sudo().browse(int(model_id)).exists()
            if not target_model:
                raise UserError(_("Selected model was not found."))
            action = ir_model._create_default_action(target_model, name=menu_name, options={})
            action_id = action.id
            action_ref = f"ir.actions.act_window,{action.id}"
        else:
            target_model, extra_config = ir_model.studio_model_create(
                menu_name, options=model_options
            )
            action = ir_model._create_default_action(
                target_model, name=menu_name, options=model_options
            )
            action_id = action.id
            action_ref = f"ir.actions.act_window,{action.id}"

        new_menu = menu_model.create(
            {
                "name": menu_name,
                "parent_id": int(parent_menu_id) if parent_menu_id else False,
                "action": action_ref,
                "sequence": 50,
            }
        )
        if extra_config and parent_menu_id:
            root = menu_model.browse(int(parent_menu_id))
            while root.parent_id:
                root = root.parent_id
            cfg_menu = env["ir.ui.menu"]._get_studio_configuration_menu(root)
            for cfg_label, cfg_model in extra_config:
                cfg_action = (
                    env["ir.actions.act_window"]
                    .with_context(studio=True)
                    .create(
                        {
                            "name": cfg_label,
                            "res_model": cfg_model.model,
                            "view_mode": "list,form",
                        }
                    )
                )
                menu_model.create(
                    {
                        "name": cfg_label,
                        "parent_id": cfg_menu.id,
                        "action": f"ir.actions.act_window,{cfg_action.id}",
                    }
                )
        return {"menu_id": new_menu.id, "action_id": action_id}

    @http.route("/web_studio/edit_menu_icon", type="jsonrpc", auth="user")
    def edit_menu_icon(self, menu_id, icon):
        _require_studio_admin()
        menu = request.env["ir.ui.menu"].with_context(studio=True).browse(int(menu_id)).exists()
        if not menu:
            raise UserError(_("Menu not found."))
        vals = {}
        self._apply_icon_vals(vals, icon)
        if vals:
            menu.write(vals)
        return True

    @http.route("/web_studio/set_background_image", type="jsonrpc", auth="user")
    def set_background_image(self, attachment_id=None, image_data=None):
        _require_studio_admin()
        raw_b64 = False
        if attachment_id:
            att = request.env["ir.attachment"].sudo().browse(int(attachment_id)).exists()
            if att and att.raw:
                raw_b64 = base64.b64encode(att.raw)
        elif image_data:
            raw_b64 = image_data.split(",", 1)[-1] if "," in image_data else image_data
        if not raw_b64:
            raise UserError(_("No background image was provided."))
        request.env.company.sudo().write({"background_image": raw_b64})
        return True

    @http.route("/web_studio/reset_background_image", type="jsonrpc", auth="user")
    def reset_background_image(self):
        _require_studio_admin()
        request.env.company.sudo().write({"background_image": False})
        return True

    @http.route("/web_studio/add_view_type", type="jsonrpc", auth="user")
    def add_view_type(
        self,
        action_id,
        action_type="ir.actions.act_window",
        res_model=None,
        view_type=None,
        args=None,
    ):
        _require_studio_admin()
        env = request.env
        action = env[action_type].with_context(studio=True).browse(int(action_id)).exists()
        if not action:
            raise UserError(_("Window action not found."))
        model_name = res_model or action.res_model
        if view_type == "activity" and model_name in env:
            mrec = env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
            if mrec and mrec.state == "manual" and not mrec.is_mail_activity:
                mrec.with_context(studio=True).write({"is_mail_activity": True})
        existing_view = (
            env["ir.ui.view"]
            .sudo()
            .search([("model", "=", model_name), ("type", "=", view_type)], limit=1)
        )
        if not existing_view and view_type in ("calendar", "gantt", "cohort", "map"):
            return {"needs_config": True, "view_type": view_type, "res_model": model_name}

        modes = [m.strip() for m in (action.view_mode or "").split(",") if m.strip()]
        if view_type and view_type not in modes:
            modes.append(view_type)
            action.write({"view_mode": ",".join(modes)})
        if args:
            action.write(args)
        return {"ok": True, "view_mode": action.view_mode}

    @http.route("/web_studio/edit_action", type="jsonrpc", auth="user")
    def edit_action(self, action_id, action_type="ir.actions.act_window", args=None):
        _require_studio_admin()
        env = request.env
        action = env[action_type].with_context(studio=True).browse(int(action_id)).exists()
        if not action:
            raise UserError(_("Action not found."))
        patch = dict(args or {})
        if "view_mode" in patch:
            new_modes = [m.strip() for m in (patch["view_mode"] or "").split(",") if m.strip()]
            if not new_modes:
                raise UserError(_("At least one view must remain active on this action."))
            # Synchronize explicit act_window.view rows if present
            if action.view_ids:
                for vw in action.view_ids:
                    if vw.view_mode in new_modes:
                        vw.with_context(studio=True).write(
                            {"sequence": (new_modes.index(vw.view_mode) + 1) * 10}
                        )
                    else:
                        vw.with_context(studio=True).unlink()
        if "groups_id" in patch:
            patch["group_ids"] = patch.pop("groups_id")
        if "group_ids" in patch and isinstance(patch["group_ids"], list):
            patch["group_ids"] = [(6, 0, [int(g) for g in patch["group_ids"]])]
        if patch:
            action.write(patch)
        return True

    @http.route("/web_studio/get_studio_view_arch", type="jsonrpc", auth="user")
    def get_studio_view_arch(self, model, view_type, view_id=False):
        _require_studio_admin()
        env = request.env
        if view_id:
            main_view = env["ir.ui.view"].sudo().browse(int(view_id)).exists()
        else:
            main_view = (
                env["ir.ui.view"]
                .sudo()
                .search(
                    [("model", "=", model), ("type", "=", view_type), ("mode", "=", "primary")],
                    order="priority asc, id asc",
                    limit=1,
                )
            )
        if not main_view:
            created = env["ir.ui.view"].create_automatic_views(model)
            main_view = created.filtered(lambda v: v.type == view_type)[:1]
        if not main_view:
            return {"studio_view_id": False, "studio_view_arch": "<data/>", "main_view_id": False}
        primary = main_view._get_closest_primary_view()
        studio_view = primary._find_studio_extension_views()[:1]
        return {
            "main_view_id": primary.id,
            "studio_view_id": studio_view.id or False,
            "studio_view_arch": studio_view.arch_db or "<data/>",
        }

    @http.route("/web_studio/restore_default_view", type="jsonrpc", auth="user")
    def restore_default_view(self, view_id):
        _require_studio_admin()
        env = request.env
        base_view = env["ir.ui.view"].sudo().browse(int(view_id)).exists()
        if not base_view:
            raise UserError(_("View not found."))
        primary = base_view._get_closest_primary_view()
        studio_views = primary._find_studio_extension_views()
        if studio_views:
            studio_views.unlink()
        return _studio_response_payload(env, primary.model, primary.id, primary.type)

    @http.route("/web_studio/edit_approval", type="jsonrpc", auth="user")
    def edit_approval(self, model, method=False, action=False, operations=None):
        _require_studio_admin()
        env = request.env
        rule_model = env["studio.approval.rule"].with_context(studio=True)
        for op in operations or []:
            op_type = op.get("type")
            rule_id = op.get("rule_id")
            if op_type == "create":
                rule_model.create_rule(
                    model,
                    method=method or False,
                    action_id=action or False,
                    notification_order=op.get("notification_order", "1"),
                )
            elif op_type == "update" and rule_id:
                rule = rule_model.browse(int(rule_id)).exists()
                if rule:
                    vals = dict(op.get("values") or {})
                    if "approver_ids" in vals and isinstance(vals["approver_ids"], list):
                        vals["approver_ids"] = [(6, 0, [int(u) for u in vals["approver_ids"]])]
                    if "users_to_notify" in vals and isinstance(vals["users_to_notify"], list):
                        vals["users_to_notify"] = [
                            (6, 0, [int(u) for u in vals["users_to_notify"]])
                        ]
                    rule.write(vals)
            elif op_type == "archive" and rule_id:
                rule = rule_model.browse(int(rule_id)).exists()
                if rule:
                    rule.write({"active": False})
        return rule_model.get_approval_spec([(model, method or False, action or False, False)])

    def _create_studio_field(self, env, model_name, node_spec):
        """Create a new manual field (and companion filename/currency fields per R4)."""
        if model_name not in env:
            raise UserError(_("Model '%s' does not exist.", model_name))
        target_cls = env[model_name]
        if not getattr(target_cls, "_auto", True):
            raise UserError(
                _(
                    "Cannot create stored custom fields on SQL view model '%s'.",
                    model_name,
                )
            )
        model_rec = env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
        if not model_rec:
            raise UserError(_("Model metadata for '%s' not found.", model_name))

        field_model = env["ir.model.fields"].with_context(studio=True)
        fdesc = node_spec.get("field_description") or {}
        ttype = fdesc.get("type") or node_spec.get("field_type") or "char"
        label = fdesc.get("field_description") or fdesc.get("string") or f"New {ttype.title()}"
        slug = _sanitize_field_slug(label)
        fname = fdesc.get("name") or f"x_studio_{slug}_{uuid.uuid4().hex[:5]}"
        if not fname.startswith("x_"):
            fname = f"x_studio_{fname}"

        vals = {
            "name": fname,
            "field_description": label,
            "model_id": model_rec.id,
            "ttype": ttype,
            "state": "manual",
        }
        if ttype == "selection":
            sel = fdesc.get("selection") or [("option_1", "Option 1"), ("option_2", "Option 2")]
            vals["selection"] = str(sel) if isinstance(sel, list) else sel
        elif ttype in ("many2one", "many2many"):
            rel_model = fdesc.get("relation")
            if not rel_model and fdesc.get("new_model_name"):
                new_m = env["ir.model"]._quick_create_model(fdesc["new_model_name"])
                rel_model = new_m.model
            if not rel_model:
                raise UserError(_("A related model is required for relational fields."))
            vals["relation"] = rel_model
            if ttype == "many2many":
                vals["relation_table"] = field_model._get_next_relation(model_name, rel_model)
        elif ttype == "one2many":
            rel_model = fdesc.get("relation")
            rel_field = fdesc.get("relation_field")
            if not rel_model or not rel_field:
                raise UserError(
                    _("One2Many fields require an existing Many2one field on the target model.")
                )
            vals["relation"] = rel_model
            vals["relation_field"] = rel_field
        elif fdesc.get("related"):
            target_f = field_model._get_related_field(model_name, fdesc["related"])
            if not target_f:
                raise UserError(_("Invalid related field chain '%s'.", fdesc["related"]))
            vals["related"] = fdesc["related"]
            vals["ttype"] = target_f.ttype
            vals["readonly"] = True
            vals["store"] = False
            if target_f.relation:
                vals["relation"] = target_f.relation

        companion_xml = []
        extra_attrs = {}
        # R4: Automatic companion filename field for non-image, non-signature binary File fields
        widget = node_spec.get("attrs", {}).get("widget") or fdesc.get("widget")
        if ttype == "binary" and widget not in ("image", "signature"):
            fn_name = f"{fname}_filename"
            field_model.create(
                {
                    "name": fn_name,
                    "field_description": _("%s Filename", label),
                    "model_id": model_rec.id,
                    "ttype": "char",
                    "state": "manual",
                }
            )
            extra_attrs["filename"] = fn_name
            companion_xml.append(f'<field name="{fn_name}" invisible="1"/>')

        # R4: Automatic companion currency field for Monetary fields
        if ttype == "monetary":
            curr_fld = fdesc.get("currency_field")
            if not curr_fld:
                existing_curr = field_model.sudo().search(
                    [
                        ("model_id", "=", model_rec.id),
                        ("ttype", "=", "many2one"),
                        ("relation", "=", "res.currency"),
                    ],
                    limit=1,
                )
                if existing_curr:
                    curr_fld = existing_curr.name
                else:
                    curr_fld = "x_studio_currency_id"
                    field_model.create(
                        {
                            "name": curr_fld,
                            "field_description": _("Currency"),
                            "model_id": model_rec.id,
                            "ttype": "many2one",
                            "relation": "res.currency",
                            "state": "manual",
                        }
                    )
                    default_model = env["ir.default"].sudo().with_context(studio=True)
                    for comp in env["res.company"].sudo().search([]):
                        if comp.currency_id:
                            default_model.set(
                                model_name, curr_fld, comp.currency_id.id, company_id=comp.id
                            )
                    companion_xml.append(f'<field name="{curr_fld}" invisible="1"/>')
            vals["currency_field"] = curr_fld

        created_field = field_model.create(vals)
        return created_field, extra_attrs, companion_xml

    def _operation_to_xpath_elements(self, env, model_name, op):
        """Translate a single Studio visual edit operation dict into `<xpath>` elements."""
        op_type = op.get("type")
        target = op.get("target") or {}
        xpath_expr = target.get("xpath_info") or op.get("xpath") or self._target_to_xpath(target)
        position = op.get("position") or "after"
        results = []

        if op_type == "add":
            node = op.get("node") or {}
            tag = node.get("tag") or "field"
            attrs = dict(node.get("attrs") or {})
            companion_xml = []
            if tag == "field" and node.get("field_description"):
                created_f, extra_attrs, companion_xml = self._create_studio_field(
                    env, model_name, node
                )
                attrs["name"] = created_f.name
                attrs.update(extra_attrs)
            xp = etree.Element("xpath", expr=xpath_expr or "//sheet", position=position)
            if tag == "group":
                gname = attrs.pop("name", f"studio_group_{uuid.uuid4().hex[:6]}")
                outer = etree.SubElement(xp, "group", name=gname)
                etree.SubElement(outer, "group", name=f"{gname}_left")
                etree.SubElement(outer, "group", name=f"{gname}_right")
            elif tag == "notebook":
                nname = attrs.pop("name", f"studio_notebook_{uuid.uuid4().hex[:6]}")
                nb = etree.SubElement(xp, "notebook", name=nname)
                pg = etree.SubElement(
                    nb, "page", string=attrs.get("string", "New Page"), name=f"{nname}_page"
                )
                etree.SubElement(pg, "group", name=f"{nname}_group")
            elif tag == "page":
                pname = attrs.pop("name", f"studio_page_{uuid.uuid4().hex[:6]}")
                pg = etree.SubElement(
                    xp, "page", string=attrs.get("string", "New Page"), name=pname
                )
                etree.SubElement(pg, "group", name=f"{pname}_group")
            else:
                el = etree.SubElement(xp, tag)
                for k, v in attrs.items():
                    if v is not None and v is not False:
                        el.set(k, str(v))
                if node.get("text"):
                    el.text = str(node["text"])
            for comp_str in companion_xml:
                xp.append(etree.fromstring(comp_str.encode("utf-8")))
            results.append(xp)

        elif op_type == "move":
            src = op.get("node") or {}
            src_xpath = src.get("xpath_info") or self._target_to_xpath(src)
            if xpath_expr and src_xpath:
                xp = etree.Element("xpath", expr=xpath_expr, position=position)
                etree.SubElement(xp, "xpath", expr=src_xpath, position="move")
                results.append(xp)

        elif op_type == "remove":
            src = op.get("target") or op.get("node") or {}
            rm_xpath = src.get("xpath_info") or self._target_to_xpath(src)
            if rm_xpath:
                results.append(etree.Element("xpath", expr=rm_xpath, position="replace"))

        elif op_type == "attributes":
            new_attrs = dict(op.get("new_attrs") or {})
            if "groups" in new_attrs and new_attrs["groups"]:
                # Validate all referenced group XML IDs exist (Edge Case spec)
                for g_xmlid in [
                    g.strip().lstrip("!") for g in str(new_attrs["groups"]).split(",") if g.strip()
                ]:
                    if not env.ref(g_xmlid, raise_if_not_found=False):
                        raise UserError(
                            _("Group '%s' does not have a valid external identifier.", g_xmlid)
                        )
            if xpath_expr:
                xp = etree.Element("xpath", expr=xpath_expr, position="attributes")
                for k, v in new_attrs.items():
                    attr_el = etree.SubElement(xp, "attribute", name=k)
                    if v is not None and v is not False and v != "":
                        attr_el.text = str(v)
                results.append(xp)

        elif op_type == "chatter":
            mrec = env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
            if mrec and mrec.state == "manual" and not mrec.is_mail_thread:
                mrec.with_context(studio=True).write(
                    {"is_mail_thread": True, "is_mail_activity": True}
                )
            xp = etree.Element("xpath", expr="//sheet", position="after")
            etree.SubElement(xp, "chatter")
            results.append(xp)

        elif op_type == "statusbar":
            fname = op.get("field_name") or "x_studio_selection_stage"
            xp = etree.Element("xpath", expr="//form/*[1]", position="before")
            hdr = etree.SubElement(xp, "header")
            etree.SubElement(
                hdr, "field", name=fname, widget="statusbar", options="{'clickable': '1'}"
            )
            results.append(xp)

        elif op_type == "buttonbox":
            xp = etree.Element("xpath", expr="//sheet/*[1]", position="before")
            etree.SubElement(xp, "div", **{"class": "oe_button_box", "name": "button_box"})
            results.append(xp)

        elif op_type == "avatar_image":
            fname = op.get("field_name") or "x_studio_image"
            if fname not in env[model_name]._fields:
                self._create_studio_field(
                    env,
                    model_name,
                    {
                        "field_description": {
                            "name": fname,
                            "type": "binary",
                            "string": _("Image"),
                            "widget": "image",
                        }
                    },
                )
            xp = etree.Element("xpath", expr="//sheet/*[1]", position="before")
            etree.SubElement(xp, "field", name=fname, widget="image", **{"class": "oe_avatar"})
            results.append(xp)

        elif op_type == "add_header_button":
            btn_name = op.get("name") or ""
            btn_type = op.get("button_type") or "object"
            btn_string = op.get("string") or _("New Button")
            xp = etree.Element("xpath", expr="//header", position="inside")
            etree.SubElement(xp, "button", name=str(btn_name), type=btn_type, string=btn_string)
            results.append(xp)

        elif op_type in ("kanban_menu", "kanban_colorpicker", "kanban_wrap_main"):
            if op_type == "kanban_menu":
                xp = etree.Element("xpath", expr="//templates/t[@t-name='card']", position="before")
                tm = etree.SubElement(xp, "t", **{"t-name": "menu"})
                a = etree.SubElement(tm, "a", type="open", **{"class": "dropdown-item"})
                a.text = _("Open")
                results.append(xp)
            elif op_type == "kanban_colorpicker":
                xp = etree.Element("xpath", expr="//templates/t[@t-name='menu']", position="inside")
                etree.SubElement(
                    xp,
                    "ul",
                    **{"class": "oe_kanban_colorpicker", "data-field": op.get("field", "color")},
                )
                results.append(xp)

        elif op_type in (
            "pivot_measures_fields",
            "graph_pivot_groupbys_fields",
            "map_popup_fields",
        ):
            field_name = op.get("field")
            if field_name:
                root_tag = (
                    "pivot"
                    if op_type == "pivot_measures_fields"
                    else ("map" if op_type == "map_popup_fields" else op.get("view_type", "graph"))
                )
                xp = etree.Element("xpath", expr=f"//{root_tag}", position="inside")
                fattrs = {"name": field_name}
                if op.get("field_type"):
                    fattrs["type"] = op["field_type"]
                etree.SubElement(xp, "field", **fattrs)
                results.append(xp)

        return results

    def _target_to_xpath(self, target):
        if not target:
            return None
        tag = target.get("tag")
        attrs = target.get("attrs") or {}
        if tag and attrs.get("name"):
            return f"//{tag}[@name='{attrs['name']}']"
        if tag:
            return f"//{tag}"
        return None

    @http.route("/web_studio/edit_view", type="jsonrpc", auth="user")
    def edit_view(self, view_id, studio_view_arch=None, operations=None, model=None, context=None):
        _require_studio_admin()
        env = request.env
        base_view = env["ir.ui.view"].sudo().browse(int(view_id)).exists()
        if not base_view:
            raise UserError(_("View %s not found.", view_id))
        model_name = model or base_view.model
        studio_view = _ensure_studio_extension_view(env, base_view)

        base_arch_xml = (
            studio_view_arch if studio_view_arch is not None else (studio_view.arch_db or "<data/>")
        )
        try:
            data_tree = etree.fromstring(base_arch_xml.encode("utf-8"))
        except etree.XMLSyntaxError:
            data_tree = etree.Element("data")

        for op in operations or []:
            for xp_el in self._operation_to_xpath_elements(env, model_name, op):
                _append_merged_xpath(data_tree, xp_el)

        new_arch = etree.tostring(data_tree, encoding="unicode", pretty_print=True)
        studio_view.with_context(studio=True).write({"arch_db": new_arch})
        studio_view.normalize()
        return _studio_response_payload(env, model_name, base_view.id, base_view.type)

    @http.route("/web_studio/rename_field", type="jsonrpc", auth="user")
    def rename_field(self, studio_view_id, studio_view_arch, model, old_name, new_name):
        _require_studio_admin()
        env = request.env
        if not new_name.startswith("x_"):
            raise UserError(_("Custom field technical names must start with 'x_'."))
        fld = (
            env["ir.model.fields"]
            .sudo()
            .search(
                [("model", "=", model), ("name", "=", old_name), ("state", "=", "manual")], limit=1
            )
        )
        if not fld:
            raise UserError(_("Custom field '%s' not found.", old_name))
        fld.with_context(studio=True).write({"name": new_name})
        # Rename companion filename field if binary
        if fld.ttype == "binary":
            comp = (
                env["ir.model.fields"]
                .sudo()
                .search(
                    [
                        ("model", "=", model),
                        ("name", "=", f"{old_name}_filename"),
                        ("state", "=", "manual"),
                    ],
                    limit=1,
                )
            )
            if comp:
                comp.with_context(studio=True).write({"name": f"{new_name}_filename"})
        if studio_view_id and studio_view_arch:
            updated_arch = studio_view_arch.replace(f'"{old_name}"', f'"{new_name}"').replace(
                f"'{old_name}'", f"'{new_name}'"
            )
            env["ir.ui.view"].with_context(studio=True).browse(int(studio_view_id)).write(
                {"arch_db": updated_arch}
            )
        return True

    @http.route("/web_studio/get_actions_for_model", type="jsonrpc", auth="user")
    def get_actions_for_model(self, model):
        _require_studio_admin()
        env = request.env
        mrec = env["ir.model"].sudo().search([("model", "=", model)], limit=1)
        if not mrec:
            return {"actions": []}
        server_acts = env["ir.actions.server"].sudo().search([("model_id", "=", mrec.id)])
        win_acts = env["ir.actions.act_window"].sudo().search([("res_model", "=", model)])
        items = [
            {"id": a.id, "name": a.name, "type": "ir.actions.server", "xml_id": a.xml_id or ""}
            for a in server_acts
        ] + [
            {"id": a.id, "name": a.name, "type": "ir.actions.act_window", "xml_id": a.xml_id or ""}
            for a in win_acts
        ]
        return {"actions": items}

    @http.route("/web_studio/edit_field", type="jsonrpc", auth="user")
    def edit_field(self, model_name, field_name, values, force_edit=False):
        _require_studio_admin()
        env = request.env
        fld = (
            env["ir.model.fields"]
            .sudo()
            .search([("model", "=", model_name), ("name", "=", field_name)], limit=1)
        )
        if not fld:
            raise UserError(_("Field '%s' not found on '%s'.", field_name, model_name))
        patch = dict(values or {})
        if "selection" in patch and fld.ttype == "selection":
            new_sel = (
                safe_eval(patch["selection"])
                if isinstance(patch["selection"], str)
                else patch["selection"]
            )
            new_keys = {row[0] for row in new_sel}
            old_keys = set(fld.selection_ids.mapped("value"))
            removed = old_keys - new_keys
            if removed and not force_edit and model_name in env:
                affected = env[model_name].sudo().search_count([(field_name, "in", list(removed))])
                if affected:
                    return {
                        "records_linked": affected,
                        "message": _(
                            "Removing these options will clear the value on %s existing record(s).",
                            affected,
                        ),
                    }
            if removed and force_edit and model_name in env:
                env[model_name].sudo().search([(field_name, "in", list(removed))]).write(
                    {field_name: False}
                )
            patch["selection"] = str(new_sel)
        fld.with_context(studio=True).write(patch)
        return {"ok": True}

    @http.route("/web_studio/edit_view_arch", type="jsonrpc", auth="user")
    def edit_view_arch(self, view_id, view_arch):
        _require_studio_admin()
        view = request.env["ir.ui.view"].with_context(studio=True).browse(int(view_id)).exists()
        if not view:
            raise UserError(_("View not found."))
        view.write({"arch_db": view_arch})
        return _studio_response_payload(request.env, view.model, view.id, view.type)

    @http.route("/web_studio/create_default_view", type="jsonrpc", auth="user")
    def create_default_view(self, model, view_type, attrs=None):
        _require_studio_admin()
        env = request.env
        attr_map = dict(attrs or {})
        if view_type == "calendar":
            ds = attr_map.get("date_start") or "create_date"
            arch = f'<calendar date_start="{ds}"/>'
        elif view_type == "gantt":
            ds = attr_map.get("date_start") or "create_date"
            de = attr_map.get("date_stop") or "write_date"
            arch = f'<gantt date_start="{ds}" date_stop="{de}"/>'
        elif view_type == "cohort":
            ds = attr_map.get("date_start") or "create_date"
            de = attr_map.get("date_stop") or "write_date"
            arch = f'<cohort date_start="{ds}" date_stop="{de}" interval="month"/>'
        elif view_type == "map":
            rp = attr_map.get("res_partner")
            if not rp:
                raise UserError(_("A Contact field is required to activate the Map view."))
            arch = f'<map res_partner="{rp}"/>'
        else:
            arch = f"<{view_type}/>"
        created = (
            env["ir.ui.view"]
            .with_context(studio=True)
            .create(
                {
                    "name": f"Studio {view_type} view for {model}",
                    "model": model,
                    "type": view_type,
                    "arch": arch,
                }
            )
        )
        return {"view_id": created.id}

    @http.route("/web_studio/get_email_alias", type="jsonrpc", auth="user")
    def get_email_alias(self, model_name):
        _require_studio_admin()
        env = request.env
        mrec = env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
        alias_domain = (
            env.company.alias_domain_id.name
            if hasattr(env.company, "alias_domain_id") and env.company.alias_domain_id
            else ""
        )
        alias = (
            env["mail.alias"]
            .sudo()
            .search([("alias_model_id", "=", mrec.id), ("alias_force_thread_id", "=", 0)], limit=1)
            if mrec and "mail.alias" in env
            else False
        )
        return {
            "alias_domain": alias_domain,
            "email_alias": alias.alias_name if alias else "",
        }

    @http.route("/web_studio/set_email_alias", type="jsonrpc", auth="user")
    def set_email_alias(self, model_name, value):
        _require_studio_admin()
        env = request.env
        mrec = env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
        if not mrec or "mail.alias" not in env:
            return False
        alias_model = env["mail.alias"].sudo()
        existing = alias_model.search(
            [("alias_model_id", "=", mrec.id), ("alias_force_thread_id", "=", 0)], limit=1
        )
        clean_val = (value or "").strip()
        if not clean_val:
            if existing:
                existing.unlink()
            return True
        if existing:
            existing.write({"alias_name": clean_val})
        else:
            alias_model.create({"alias_name": clean_val, "alias_model_id": mrec.id})
        return True

    @http.route("/web_studio/get_field_infos", type="jsonrpc", auth="user")
    def get_field_infos(self, model_name, field_name):
        _require_studio_admin()
        env = request.env
        fld = (
            env["ir.model.fields"]
            .sudo()
            .search([("model", "=", model_name), ("name", "=", field_name)], limit=1)
        )
        default_val = (
            env["ir.default"].sudo()._get(model_name, field_name, company_id=env.company.id)
        )
        return {
            "default_value": default_val,
            "tracking": bool(fld.tracking) if fld else False,
            "manual": fld.state == "manual" if fld else False,
        }

    @http.route("/web_studio/set_default_value", type="jsonrpc", auth="user")
    def set_default_value(self, model_name, field_name, value):
        _require_studio_admin()
        request.env["ir.default"].sudo().with_context(studio=True).set(
            model_name, field_name, value, company_id=request.env.company.id
        )
        return True

    @http.route("/web_studio/set_field_tracking", type="jsonrpc", auth="user")
    def set_field_tracking(self, model_name, field_name, tracking):
        _require_studio_admin()
        fld = (
            request.env["ir.model.fields"]
            .sudo()
            .search([("model", "=", model_name), ("name", "=", field_name)], limit=1)
        )
        if fld:
            fld.with_context(studio=True).write({"tracking": 100 if tracking else 0})
        return True

    @http.route("/web_studio/set_currency", type="jsonrpc", auth="user")
    def set_currency(self, model_name, field_name, value):
        _require_studio_admin()
        fld = (
            request.env["ir.model.fields"]
            .sudo()
            .search([("model", "=", model_name), ("name", "=", field_name)], limit=1)
        )
        if fld:
            fld.with_context(studio=True).write({"currency_field": value})
        return True

    @http.route("/web_studio/create_inline_view", type="jsonrpc", auth="user")
    def create_inline_view(self, model, view_id, field_name, subview_type, subview_xpath):
        _require_studio_admin()
        env = request.env
        base_view = env["ir.ui.view"].sudo().browse(int(view_id)).exists()
        if not base_view:
            raise UserError(_("Parent view not found."))
        fld = (
            env["ir.model.fields"]
            .sudo()
            .search([("model", "=", model), ("name", "=", field_name)], limit=1)
        )
        if not fld or not fld.relation:
            raise UserError(_("Relational field '%s' not found.", field_name))
        sub_res = env[fld.relation].get_views([(False, subview_type)])
        sub_arch = sub_res["views"][subview_type]["arch"]
        sub_tree = etree.fromstring(sub_arch.encode("utf-8"))
        # Strip nested chatter from inline subview
        for ch in sub_tree.xpath("//chatter | //div[contains(@class, 'oe_chatter')]"):
            parent = ch.getparent()
            if parent is not None:
                parent.remove(ch)

        studio_view = _ensure_studio_extension_view(env, base_view)
        data_tree = etree.fromstring((studio_view.arch_db or "<data/>").encode("utf-8"))
        xp = etree.SubElement(
            data_tree,
            "xpath",
            expr=subview_xpath or f"//field[@name='{field_name}']",
            position="inside",
        )
        xp.append(sub_tree)
        studio_view.with_context(studio=True).write(
            {"arch_db": etree.tostring(data_tree, encoding="unicode", pretty_print=True)}
        )
        return _studio_response_payload(env, model, base_view.id, base_view.type)
