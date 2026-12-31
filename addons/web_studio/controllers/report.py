# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import uuid

from lxml import etree
from odoo import _, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request


def _require_studio_admin():
    if not request.env.is_system():
        raise AccessError(_("Only System Administrators may edit Studio reports or XML resources."))


class WebStudioReportController(http.Controller):
    @http.route("/web_studio/create_new_report", type="jsonrpc", auth="user")
    def create_new_report(self, model_name, layout="web.external_layout", context=None):
        _require_studio_admin()
        env = request.env
        mrec = env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
        if not mrec:
            raise UserError(_("Model '%s' not found.", model_name))

        uid_code = uuid.uuid4().hex[:8]
        doc_key = f"studio_customization.report_{model_name.replace('.', '_')}_doc_{uid_code}"
        wrap_key = f"studio_customization.report_{model_name.replace('.', '_')}_{uid_code}"
        layout_call = (
            layout
            if layout
            in (
                "web.external_layout",
                "web.internal_layout",
                "web.basic_layout",
            )
            else "web.external_layout"
        )

        doc_arch = (
            f'<t t-name="{doc_key}">'
            f'<t t-call="{layout_call}">'
            '<div class="page">'
            '<h2><span t-field="doc.display_name"/></h2>'
            '<div class="row mt-3"><div class="col-12">'
            '<p>Edit this template or type "/" to insert dynamic fields and tables.</p>'
            "</div></div>"
            "</div>"
            "</t></t>"
        )
        wrap_arch = (
            f'<t t-name="{wrap_key}">'
            '<t t-call="web.html_container">'
            '<t t-foreach="docs" t-as="doc">'
            f'<t t-call="{doc_key}"/>'
            "</t></t></t>"
        )
        view_model = env["ir.ui.view"].with_context(studio=True)
        view_model.create(
            {
                "name": f"{mrec.name} Report Document",
                "type": "qweb",
                "key": doc_key,
                "arch": doc_arch,
            }
        )
        view_model.create(
            {
                "name": f"{mrec.name} Report Wrapper",
                "type": "qweb",
                "key": wrap_key,
                "arch": wrap_arch,
            }
        )
        report_action = (
            env["ir.actions.report"]
            .with_context(studio=True)
            .create(
                {
                    "name": _("%s Report", mrec.name),
                    "model": model_name,
                    "report_type": "qweb-pdf",
                    "report_name": wrap_key,
                    "binding_model_id": mrec.id,
                    "binding_type": "report",
                }
            )
        )
        return {
            "id": report_action.id,
            "name": report_action.name,
            "report_name": report_action.report_name,
        }

    @http.route("/web_studio/print_report", type="jsonrpc", auth="user")
    def print_report(self, report_id, record_id):
        _require_studio_admin()
        report = request.env["ir.actions.report"].sudo().browse(int(report_id)).exists()
        if not report:
            raise UserError(_("Report not found."))
        return report.with_context(discard_logo_check=True).report_action([int(record_id)])

    def _render_report_safe_html(self, report, record_id):
        env = request.env
        rec_ids = [int(record_id)] if record_id else []
        if not rec_ids and report.model in env:
            first_rec = env[report.model].sudo().search([], limit=1)
            if first_rec:
                rec_ids = [first_rec.id]
        try:
            with env.cr.savepoint():
                html_bytes, _ = (
                    env["ir.actions.report"]
                    .with_context(studio_report_editor=True)
                    ._render_qweb_html(report.report_name, rec_ids)
                )
                return html_bytes.decode("utf-8", errors="replace"), None
        except Exception as err:
            return "", str(err)

    @http.route("/web_studio/load_report_editor", type="jsonrpc", auth="user")
    def load_report_editor(self, report_id, record_id=False):
        _require_studio_admin()
        env = request.env
        report = env["ir.actions.report"].sudo().browse(int(report_id)).exists()
        if not report:
            raise UserError(_("Report not found."))
        if not record_id and report.model in env:
            first = env[report.model].sudo().search([], limit=1)
            record_id = first.id if first else False

        html_content, qweb_err = self._render_report_safe_html(report, record_id)
        view_env = env["ir.ui.view"].sudo()
        main_view = view_env._get_template_view(report.report_name, raise_if_not_found=False)
        return {
            "report": {
                "id": report.id,
                "name": report.name,
                "model": report.model,
                "report_name": report.report_name,
                "paperformat_id": [report.paperformat_id.id, report.paperformat_id.name]
                if report.paperformat_id
                else False,
                "binding_model_id": bool(report.binding_model_id),
                "group_ids": [{"id": g.id, "name": g.display_name} for g in report.group_ids],
            },
            "record_id": record_id,
            "paperformat": report._read_paper_format_measures(),
            "report_html": html_content,
            "report_qweb": main_view.arch_db if main_view else "",
            "main_view_id": main_view.id if main_view else False,
            "qweb_error": qweb_err,
        }

    @http.route("/web_studio/get_report_html", type="jsonrpc", auth="user")
    def get_report_html(self, report_id, record_id=False):
        _require_studio_admin()
        report = request.env["ir.actions.report"].sudo().browse(int(report_id)).exists()
        if not report:
            raise UserError(_("Report not found."))
        html_content, qweb_err = self._render_report_safe_html(report, record_id)
        return {"report_html": html_content, "qweb_error": qweb_err}

    @http.route("/web_studio/get_report_qweb", type="jsonrpc", auth="user")
    def get_report_qweb(self, report_id, record_id=False):
        _require_studio_admin()
        env = request.env
        report = env["ir.actions.report"].sudo().browse(int(report_id)).exists()
        if not report:
            raise UserError(_("Report not found."))
        view = (
            env["ir.ui.view"]
            .sudo()
            ._get_template_view(report.report_name, raise_if_not_found=False)
        )
        html_content, qweb_err = self._render_report_safe_html(report, record_id)
        return {
            "report_qweb": view.arch_db if view else "",
            "report_html": html_content,
            "qweb_error": qweb_err,
        }

    @http.route("/web_studio/save_report", type="jsonrpc", auth="user")
    def save_report(self, report_id, record_id=False, report_changes=None, xml_verbatim=None):
        _require_studio_admin()
        env = request.env
        report = env["ir.actions.report"].with_context(studio=True).browse(int(report_id)).exists()
        if not report:
            raise UserError(_("Report not found."))

        with env.cr.savepoint():
            if report_changes:
                patch = {}
                if "name" in report_changes:
                    patch["name"] = report_changes["name"]
                if "paperformat_id" in report_changes:
                    patch["paperformat_id"] = report_changes["paperformat_id"] or False
                if "binding_model_id" in report_changes:
                    mrec = env["ir.model"].sudo().search([("model", "=", report.model)], limit=1)
                    patch["binding_model_id"] = (
                        mrec.id if report_changes["binding_model_id"] and mrec else False
                    )
                raw_groups = report_changes.get("group_ids", report_changes.get("groups_id"))
                if isinstance(raw_groups, list):
                    patch["group_ids"] = [(6, 0, [int(g) for g in raw_groups])]
                if patch:
                    report.write(patch)

            for view_id_raw, new_arch in (xml_verbatim or {}).items():
                target_view = env["ir.ui.view"].sudo().browse(int(view_id_raw)).exists()
                if not target_view:
                    continue
                # R8: Create inactive backup copy before applying report edit
                backup_key = f"web_studio.__backup__.{target_view.key or target_view.id}"
                existing_backup = (
                    env["ir.ui.view"]
                    .sudo()
                    .with_context(active_test=False)
                    .search([("key", "=", backup_key)], limit=1)
                )
                if not existing_backup:
                    env["ir.ui.view"].sudo().create(
                        {
                            "name": f"Backup: {target_view.name}",
                            "type": "qweb",
                            "key": backup_key,
                            "active": False,
                            "arch": target_view.arch_db,
                        }
                    )
                diff_key = f"web_studio.report_editor_customization_diff.view.{target_view.id}"
                diff_arch = env["ir.ui.view"]._get_qweb_xpath_diff(target_view.arch_db, new_arch)
                diff_view = (
                    env["ir.ui.view"]
                    .sudo()
                    .with_context(active_test=False)
                    .search([("key", "=", diff_key)], limit=1)
                )
                if diff_view:
                    diff_view.with_context(studio=True).write(
                        {"arch_db": diff_arch, "active": True}
                    )
                else:
                    env["ir.ui.view"].with_context(studio=True).create(
                        {
                            "name": f"Studio Report Customization ({target_view.name})",
                            "type": "qweb",
                            "key": diff_key,
                            "inherit_id": target_view.id,
                            "mode": "extension",
                            "priority": 9999999,
                            "arch": diff_arch,
                        }
                    )

            html_content, qweb_err = self._render_report_safe_html(report, record_id)
            if qweb_err:
                raise UserError(_("Report template error: %s", qweb_err))
        return {"ok": True, "report_html": html_content}

    @http.route("/web_studio/reset_report_archs", type="jsonrpc", auth="user")
    def reset_report_archs(self, report_id, include_web_layout=False):
        _require_studio_admin()
        env = request.env
        report = env["ir.actions.report"].sudo().browse(int(report_id)).exists()
        if not report:
            raise UserError(_("Report not found."))
        diff_views = (
            env["ir.ui.view"]
            .sudo()
            .search([("key", "=like", "web_studio.report_editor_customization_diff.view.%")])
        )
        if diff_views:
            diff_views.write({"active": False})
        return {"ok": True}

    @http.route("/web_studio/get_report_resources", type="jsonrpc", auth="user")
    def get_report_resources(self, report_id):
        _require_studio_admin()
        env = request.env
        report = env["ir.actions.report"].sudo().browse(int(report_id)).exists()
        if not report:
            return {"views": [], "main_view_id": False}
        root_view = (
            env["ir.ui.view"]
            .sudo()
            ._get_template_view(report.report_name, raise_if_not_found=False)
        )
        if not root_view:
            return {"views": [], "main_view_id": False}

        collected = []
        visited = set()

        def walk_view(v):
            if not v or v.id in visited:
                return
            visited.add(v.id)
            collected.append(
                {
                    "id": v.id,
                    "name": v.name,
                    "key": v.key or "",
                    "arch": v.arch_db or "",
                    "active": v.active,
                    "inherit_id": v.inherit_id.id or False,
                }
            )
            try:
                tree = etree.fromstring((v.arch_db or "<t/>").encode("utf-8"))
                for tcall in tree.xpath("//*[@t-call]"):
                    called_key = tcall.get("t-call")
                    if called_key and not called_key.startswith("{"):
                        sub = (
                            env["ir.ui.view"]
                            .sudo()
                            ._get_template_view(called_key, raise_if_not_found=False)
                        )
                        if sub:
                            walk_view(sub)
            except Exception:
                pass
            # Include the parent template(s) the view inherits from: e.g.
            # sale.document_tax_totals inherits account.document_tax_totals_template,
            # which renders the tax totals block of the report.
            if v.inherit_id:
                walk_view(v.inherit_id)
            for child in env["ir.ui.view"].sudo().search([("inherit_id", "=", v.id)]):
                walk_view(child)

        walk_view(root_view)
        return {"main_view_id": root_view.id, "views": collected}

    @http.route("/web_studio/get_xml_editor_resources", type="jsonrpc", auth="user")
    def get_xml_editor_resources(self, key):
        _require_studio_admin()
        env = request.env
        view_model = env["ir.ui.view"].sudo().with_context(active_test=False)
        main_view = (
            view_model.browse(int(key))
            if str(key).isdigit()
            else view_model.search([("key", "=", key)], limit=1)
        )
        if not main_view.exists():
            return {"main_view_key": key, "views": []}
        primary = main_view._get_closest_primary_view()
        family = primary | view_model.search([("inherit_id", "child_of", primary.id)])
        return {
            "main_view_key": primary.id,
            "views": [
                {
                    "id": v.id,
                    "name": v.name,
                    "key": v.key or "",
                    "xml_id": v.xml_id or "",
                    "arch": v.arch_db or "",
                    "active": v.active,
                    "priority": v.priority,
                    "inherit_id": v.inherit_id.id or False,
                }
                for v in family.sorted(key=lambda r: (r.priority, r.id))
            ],
        }

    @http.route("/web_studio/get_view_translations", type="jsonrpc", auth="user")
    def get_view_translations(self, view_id):
        _require_studio_admin()
        env = request.env
        view = env["ir.ui.view"].sudo().browse(int(view_id)).exists()
        if not view:
            raise UserError(_("View not found."))
        langs = env["res.lang"].sudo().search([("active", "=", True)])
        lang_rows = [{"code": lg.code, "name": lg.name} for lg in langs]
        terms = {}
        try:
            tree = etree.fromstring((view.arch_db or "<data/>").encode("utf-8"))
            for el in tree.iter():
                for txt in (el.text, el.get("string"), el.get("placeholder")):
                    if txt and txt.strip():
                        clean = txt.strip()
                        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]
                        terms[digest] = clean
        except Exception:
            pass
        return {
            "view_id": view.id,
            "languages": lang_rows,
            "terms": [{"digest": d, "source": s, "values": {}} for d, s in terms.items()],
        }

    @http.route("/web_studio/save_view_translations", type="jsonrpc", auth="user")
    def save_view_translations(self, view_id, translations):
        _require_studio_admin()
        env = request.env
        view = env["ir.ui.view"].sudo().browse(int(view_id)).exists()
        if not view:
            raise UserError(_("View not found."))
        for lang_code, mapping in (translations or {}).items():
            if mapping:
                view.with_context(lang=lang_code).update_field_translations("arch_db", mapping)
        return {"ok": True}
