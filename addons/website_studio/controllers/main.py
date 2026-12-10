# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re

from odoo import _, http
from odoo.exceptions import AccessError
from odoo.http import request

FORM_ACTION_PATTERN = re.compile(r'action="/website/form/([^"/?#]+)"')
NON_EDITABLE_PATTERN = re.compile(r'data-editable-form="false"')


def _slugify_segment(label):
    cleaned = re.sub(r"[^a-z0-9]+", "-", (label or "").strip().lower()).strip("-")
    return cleaned or "form"


def _assert_studio_manager():
    if not request.env.user.has_group("base.group_system"):
        raise AccessError(_("Studio administrator privileges are required for this operation."))


def _route_url_exists(url, website):
    page_domain = [("url", "=", url)]
    if website:
        page_domain.append(("website_id", "in", [False, website.id]))
    if request.env["website.page"].sudo().search_count(page_domain):
        return True
    try:
        routing_map = request.env["ir.http"].routing_map()
        adapter = routing_map.bind("")
        adapter.match(url)
        return True
    except Exception:
        return False


PAGES_RPC_ROUTE = "/website_studio/get_website_pages"


class StudioPagesBridgeController(http.Controller):
    @http.route("/website_studio/get_model_flags", type="jsonrpc", auth="user")
    def get_model_flags(self, res_model):
        model_cls = request.env.registry.get(res_model)
        if not model_cls:
            return {"transient": True, "is_abstract": True, "is_auto": False, "is_concrete": False}
        is_abstract = bool(getattr(model_cls, "_abstract", False))
        is_transient = bool(getattr(model_cls, "_transient", False))
        is_auto = bool(getattr(model_cls, "_auto", True))
        return {
            "transient": is_transient,
            "is_abstract": is_abstract,
            "is_auto": is_auto,
            "is_concrete": (not is_abstract) and (not is_transient) and is_auto,
        }

    @http.route("/website_studio/get_selectable_model_ids", type="jsonrpc", auth="user")
    def get_selectable_model_ids(self):
        _assert_studio_manager()
        all_models = request.env["ir.model"].sudo().search([("transient", "=", False)])
        ids = []
        for rec in all_models:
            cls = request.env.registry.get(rec.model)
            if cls and not getattr(cls, "_abstract", False) and getattr(cls, "_auto", True):
                ids.append(rec.id)
        return ids

    @http.route("/website_studio/create_form", type="jsonrpc", auth="user")
    def create_form(self, res_model, website_id=False):
        _assert_studio_manager()
        model_rec = request.env["ir.model"].sudo().search([("model", "=", res_model)], limit=1)
        if not model_rec or res_model not in request.env:
            return {"url": False}

        updates = {"website_form_access": True}
        if not model_rec.website_form_label:
            updates["website_form_label"] = _("Create %s", model_rec.name)
        if not model_rec.website_form_key:
            updates["website_form_key"] = f"website_studio.{res_model}"
        model_rec.write(updates)

        target_fields = request.env[res_model]._fields
        primary_field = (
            "name"
            if "name" in target_fields
            else ("x_name" if "x_name" in target_fields else False)
        )
        if primary_field:
            request.env["ir.model.fields"].sudo().formbuilder_whitelist(res_model, [primary_field])

        Website = request.env["website"].sudo()
        website = Website.browse(int(website_id)).exists() if website_id else request.env.website
        if not website:
            website = Website.search([], limit=1)

        page_title = model_rec.name or res_model
        slug = _slugify_segment(page_title)
        candidate_url = f"/{slug}"
        if _route_url_exists(candidate_url, website):
            page_title = f"{page_title} Form"
            candidate_url = f"/{_slugify_segment(page_title)}"
            idx = 2
            while _route_url_exists(candidate_url, website):
                candidate_url = f"/{_slugify_segment(page_title)}-{idx}"
                idx += 1

        field_snippet = ""
        if primary_field:
            field_label = target_fields[primary_field].string or _("Name")
            field_snippet = str(
                request.env["ir.qweb"]._render(
                    "website_studio.default_form_field_name",
                    {
                        "field_name": primary_field,
                        "field_label": field_label,
                    },
                )
            )

        arch = f"""
<t name="{page_title}" t-name="website_studio.form_{slug}">
    <t t-call="website.layout">
        <div id="wrap" class="oe_structure">
            <section class="s_website_form py-5" data-vcss="001" data-snippet="s_website_form">
                <div class="container" style="max-width: 720px;">
                    <h1 class="mb-4">{page_title}</h1>
                    <form action="/website/form/{res_model}"
                          method="post"
                          enctype="multipart/form-data"
                          class="o_mark_required"
                          data-model_name="{res_model}"
                          data-success-mode="redirect"
                          data-success-page="/contactus-thank-you">
                        <div class="s_website_form_rows row g-3">
                            {field_snippet}
                            <div class="col-12 s_website_form_submit pt-2">
                                <a href="#" role="button"
                                   class="btn btn-primary s_website_form_send">
                                    Submit
                                </a>
                                <span id="s_website_form_result"/>
                            </div>
                        </div>
                    </form>
                </div>
            </section>
        </div>
    </t>
</t>
""".strip()

        IrView = request.env["ir.ui.view"].sudo()
        view_key = f"website_studio.form_{slug}"
        suffix = 2
        while IrView.with_context(active_test=False).search_count([("key", "=", view_key)]):
            view_key = f"website_studio.form_{slug}_{suffix}"
            suffix += 1

        view = IrView.create(
            {
                "name": page_title,
                "type": "qweb",
                "key": view_key,
                "arch": arch,
                "website_id": website.id if website else False,
            }
        )
        page = (
            request.env["website.page"]
            .sudo()
            .create(
                {
                    "url": candidate_url,
                    "view_id": view.id,
                    "website_id": website.id if website else False,
                    "is_published": True,
                }
            )
        )
        if website and website.menu_id:
            request.env["website.menu"].sudo().create(
                {
                    "name": page_title,
                    "url": page.url,
                    "page_id": page.id,
                    "parent_id": website.menu_id.id,
                    "website_id": website.id,
                }
            )
        return {"url": page.url, "page_id": page.id, "name": page_title}

    @http.route("/website_studio/get_forms", type="jsonrpc", auth="user")
    def get_forms(self, res_model):
        _assert_studio_manager()
        views = (
            request.env["ir.ui.view"]
            .sudo()
            .search(
                [
                    ("type", "=", "qweb"),
                    ("arch_db", "ilike", f"/website/form/{res_model}"),
                ]
            )
        )
        matching_view_ids = []
        for view in views:
            arch = view.arch_db or ""
            if NON_EDITABLE_PATTERN.search(arch):
                continue
            if res_model in FORM_ACTION_PATTERN.findall(arch):
                matching_view_ids.append(view.id)
        if not matching_view_ids:
            return []
        pages = request.env["website.page"].sudo().search([("view_id", "in", matching_view_ids)])
        return [
            {
                "id": p.id,
                "name": p.name or p.view_id.name or p.url,
                "url": p.url,
                "website_id": [p.website_id.id, p.website_id.name] if p.website_id else False,
            }
            for p in pages
        ]

    @http.route(PAGES_RPC_ROUTE, type="jsonrpc", auth="user")
    def get_website_pages(self, res_model):
        _assert_studio_manager()
        pages = (
            request.env["website.controller.page"]
            .sudo()
            .search([("model", "=", res_model)], order="name asc, id asc")
        )
        websites = request.env["website"].sudo().search([], order="sequence asc, id asc")
        return {
            "pages": [
                {
                    "id": p.id,
                    "name": p.name,
                    "name_slugified": p.name_slugified,
                    "website_id": [p.website_id.id, p.website_id.name] if p.website_id else False,
                    "url": f"/model/{p.name_slugified}" if p.name_slugified else "",
                    "is_published": bool(p.is_published),
                }
                for p in pages
            ],
            "websites": [{"id": w.id, "name": w.name} for w in websites],
        }
