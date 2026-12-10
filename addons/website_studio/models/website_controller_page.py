# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from copy import deepcopy

from lxml import etree
from odoo import _, api, fields, models

PREFERRED_IMAGES = (
    "image_512",
    "image_1024",
    "image_256",
    "image_1920",
    "image_128",
)


def _resolve_model_slot_fields(target_env_model):
    """Inspect a concrete model and pick matching field descriptors per placeholder slot."""
    fmap = target_env_model._fields

    rec_name = target_env_model._rec_name
    if rec_name and rec_name in fmap and fmap[rec_name].type in ("char", "text", "html"):
        title_field = rec_name
    else:
        title_field = "display_name"

    monetary_field = None
    currency_field = None
    for fname, field_obj in fmap.items():
        if fname.startswith("_") or field_obj.type != "monetary":
            continue
        monetary_field = fname
        currency_field = field_obj.get_currency_field(target_env_model)
        break

    tags_field = None
    tag_color_field = None
    for candidate in ("tag_ids", "x_studio_tag_ids"):
        fobj = fmap.get(candidate)
        if fobj and fobj.type == "many2many" and fobj.comodel_name in target_env_model.env:
            tags_field = candidate
            comodel_fields = target_env_model.env[fobj.comodel_name]._fields
            if "color" in comodel_fields:
                tag_color_field = "color"
            elif "x_color" in comodel_fields:
                tag_color_field = "x_color"
            break

    image_field = None
    for candidate in PREFERRED_IMAGES:
        fobj = fmap.get(candidate)
        if fobj and fobj.type == "binary":
            image_field = candidate
            break
    if not image_field:
        for fname, fobj in fmap.items():
            if "image" in fname and fobj.type == "binary" and not fname.startswith("_"):
                image_field = fname
                break

    html_field = None
    if (
        "x_studio_website_description" in fmap
        and fmap["x_studio_website_description"].type == "html"
    ):
        html_field = "x_studio_website_description"
    else:
        for fname, fobj in fmap.items():
            if fobj.type == "html" and not fname.startswith("_"):
                html_field = fname
                break

    return {
        "name": title_field,
        "monetary": monetary_field,
        "currency": currency_field,
        "tags": tags_field,
        "tag_color": tag_color_field,
        "image": image_field,
        "html": html_field,
    }


def _build_slot_element(placeholder, slots):
    kind = placeholder.get("name") or placeholder.get("data-slot")
    var_name = placeholder.get("data-record-var", "record")
    extra_cls = placeholder.get("class", "")

    if kind == "name":
        tag_name = placeholder.get("data-tag", "span")
        el = etree.Element(tag_name)
        el.set("t-field", f"{var_name}.{slots['name']}")
        if extra_cls:
            el.set("class", extra_cls)
        return el

    if kind == "monetary" and slots["monetary"]:
        el = etree.Element(placeholder.get("data-tag", "span"))
        el.set("t-field", f"{var_name}.{slots['monetary']}")
        if slots["currency"]:
            el.set(
                "t-options",
                f"{{'widget': 'monetary', 'display_currency': {var_name}.{slots['currency']}}}",
            )
        if extra_cls:
            el.set("class", extra_cls)
        return el

    if kind == "tags" and slots["tags"]:
        wrap = etree.Element("div")
        wrap.set("class", extra_cls or "d-flex flex-wrap gap-1 mt-2")
        loop = etree.SubElement(wrap, "t")
        loop.set("t-foreach", f"{var_name}.{slots['tags']}")
        loop.set("t-as", "tag_item")
        badge = etree.SubElement(loop, "span")
        if slots["tag_color"]:
            color_expr = f"{{{{ tag_item.{slots['tag_color']} or 0 }}}}"
            badge.set(
                "t-attf-class",
                f"badge rounded-pill text-bg-light border o_tag_color_{color_expr}",
            )
        else:
            badge.set("class", "badge rounded-pill text-bg-light border")
        badge.set("t-out", "tag_item.display_name")
        return wrap

    if kind == "image" and slots["image"]:
        wrapper = etree.Element("div")
        wrapper.set("t-if", f"{var_name}.{slots['image']}")
        wrapper.set("class", extra_cls or "o_wstudio_card_media")
        img = etree.SubElement(wrapper, "img")
        img.set(
            "t-attf-src",
            f"/web/image/{{{{ {var_name}._name }}}}/{{{{ {var_name}.id }}}}/{slots['image']}",
        )
        img.set("t-att-alt", f"{var_name}.{slots['name']}")
        img.set("class", "img-fluid w-100 h-100 object-fit-cover")
        return wrapper

    if kind == "html" and slots["html"]:
        el = etree.Element("div")
        el.set("t-field", f"{var_name}.{slots['html']}")
        if extra_cls:
            el.set("class", extra_cls)
        return el

    return None


CREATE_PAGE_CTX = "website_studio.create_page"


class StudioWebsiteControllerPage(models.Model):
    _name = "website.controller.page"
    _inherit = ["website.controller.page", "studio.mixin"]

    def _default_name(self):
        model_name = self.env.context.get("default_model")
        if model_name:
            rec = self.env["ir.model"].sudo().search([("model", "=", model_name)], limit=1)
            if rec:
                return rec.name
        return ""

    name = fields.Char(default=_default_name)
    use_menu = fields.Boolean(
        string="Create Website Menu",
        compute="_compute_creation_flags",
        inverse="_inverse_noop",
        store=False,
    )
    auto_single_page = fields.Boolean(
        string="Create Single Page",
        compute="_compute_creation_flags",
        inverse="_inverse_noop",
        store=False,
    )

    def _compute_creation_flags(self):
        default_menu = bool(self.env.context.get("default_use_menu"))
        default_single = bool(self.env.context.get("default_auto_single_page"))
        for rec in self:
            is_unsaved = not isinstance(rec.id, int)
            rec.use_menu = default_menu if is_unsaved else False
            rec.auto_single_page = default_single if is_unsaved else False

    def _inverse_noop(self):
        return None

    @api.model
    def _ensure_studio_description_field(self, model_rec):
        target_model = self.env[model_rec.model]
        if "x_studio_website_description" in target_model._fields:
            return
        IrModelFields = self.env["ir.model.fields"].sudo()
        existing = IrModelFields.search(
            [
                ("model_id", "=", model_rec.id),
                ("name", "=", "x_studio_website_description"),
            ],
            limit=1,
        )
        if not existing:
            IrModelFields.create(
                {
                    "model_id": model_rec.id,
                    "name": "x_studio_website_description",
                    "field_description": _("Website Description"),
                    "ttype": "html",
                    "state": "manual",
                }
            )

    @api.model
    def _replace_arch_placeholders(self, arch_tree, target_model_name):
        root = deepcopy(arch_tree)
        slots = _resolve_model_slot_fields(self.env[target_model_name])
        for node in list(root.xpath(".//studio_placeholder")):
            parent = node.getparent()
            if parent is None:
                continue
            replacement = _build_slot_element(node, slots)
            idx = list(parent).index(node)
            parent.remove(node)
            if replacement is not None:
                parent.insert(idx, replacement)
            elif (
                parent.get("data-strip-if-empty") == "1"
                and len(parent) == 0
                and not (parent.text or "").strip()
            ):
                grandparent = parent.getparent()
                if grandparent is not None:
                    grandparent.remove(parent)
        return root

    @api.model
    def adapt_arch_to_model(self, arch_xml, target_model_name):
        if isinstance(arch_xml, bytes):
            tree = etree.fromstring(arch_xml)
        elif isinstance(arch_xml, str):
            tree = etree.fromstring(arch_xml.encode("utf-8"))
        else:
            tree = arch_xml
        adapted = self._replace_arch_placeholders(tree, target_model_name)
        return etree.tostring(adapted, encoding="unicode")

    @api.model
    def _create_auto_view(
        self, template_xmlid, target_model_name, view_name, website_id=False, key_suffix=""
    ):
        base_tpl = self.env.ref(template_xmlid).sudo()
        adapted_arch = self.adapt_arch_to_model(base_tpl.arch, target_model_name)
        safe_model = target_model_name.replace(".", "_")
        seq_token = self.env["ir.sequence"].sudo().next_by_code("base.res_partner") or ""
        unique_key = f"website_studio.page_{safe_model}_{key_suffix}_{seq_token}".rstrip("_")
        # Guarantee key uniqueness even without a partner sequence
        IrView = self.env["ir.ui.view"].sudo()
        counter = 1
        candidate_key = unique_key
        while IrView.with_context(active_test=False).search_count([("key", "=", candidate_key)]):
            counter += 1
            candidate_key = f"{unique_key}_{counter}"
        view_vals = {
            "name": view_name,
            "type": "qweb",
            "key": candidate_key,
            "arch": adapted_arch,
        }
        if website_id:
            view_vals["website_id"] = website_id
        return IrView.create(view_vals)

    @api.model
    def _ensure_expose_read_access(self, model_rec):
        group = self.env.ref("website.website_page_controller_expose", raise_if_not_found=False)
        if not group:
            return
        IrAccess = self.env["ir.access"].sudo()
        exists = IrAccess.search_count(
            [
                ("model_id", "=", model_rec.id),
                ("group_id", "=", group.id),
            ]
        )
        if not exists:
            IrAccess.create(
                {
                    "name": f"website_studio expose read {model_rec.model}",
                    "model_id": model_rec.id,
                    "group_id": group.id,
                    "operation": "r",
                }
            )

    def _resolve_target_model_record(self, vals):
        IrModel = self.env["ir.model"].sudo()
        if vals.get("model_id"):
            return IrModel.browse(vals["model_id"]).exists()
        model_name = vals.get("model") or self.env.context.get("default_model")
        if model_name:
            return IrModel.search([("model", "=", model_name)], limit=1)
        return IrModel

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(CREATE_PAGE_CTX):
            return super().create(vals_list)

        menu_requests = []
        prepared_list = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            want_menu = vals.pop("use_menu", bool(self.env.context.get("default_use_menu")))
            want_single = vals.pop(
                "auto_single_page", bool(self.env.context.get("default_auto_single_page"))
            )
            model_rec = self._resolve_target_model_record(vals)
            if model_rec and model_rec.model in self.env:
                vals.setdefault("model_id", model_rec.id)
                page_label = vals.get("name") or model_rec.name
                vals.setdefault("name", page_label)
                site_id = vals.get("website_id") or False
                self._ensure_studio_description_field(model_rec)
                if not vals.get("view_id"):
                    listing_view = self._create_auto_view(
                        "website_studio.default_listing",
                        model_rec.model,
                        f"{page_label} Listing",
                        website_id=site_id,
                        key_suffix="list",
                    )
                    vals["view_id"] = listing_view.id
                if want_single and not vals.get("record_view_id"):
                    detail_view = self._create_auto_view(
                        "website_studio.default_record_page",
                        model_rec.model,
                        f"{page_label} Record",
                        website_id=site_id,
                        key_suffix="record",
                    )
                    vals["record_view_id"] = detail_view.id
                self._ensure_expose_read_access(model_rec)
            menu_requests.append((want_menu, bool(vals.get("menu_ids"))))
            prepared_list.append(vals)

        pages = super().create(prepared_list)
        Website = self.env["website"].sudo()
        WebsiteMenu = self.env["website.menu"].sudo()
        for page, (want_menu, has_menus) in zip(pages, menu_requests, strict=True):
            if want_menu and not has_menus and page.name_slugified:
                target_site = (
                    page.website_id.sudo() or self.env.website or Website.search([], limit=1)
                )
                if target_site:
                    menu = WebsiteMenu.create(
                        {
                            "name": page.name or page.name_slugified,
                            "url": f"/model/{page.name_slugified}",
                            "parent_id": target_site.menu_id.id,
                            "website_id": target_site.id,
                        }
                    )
                    page.sudo().write({"menu_ids": [(4, menu.id)]})
        pages.invalidate_recordset(["use_menu", "auto_single_page"])
        return pages
