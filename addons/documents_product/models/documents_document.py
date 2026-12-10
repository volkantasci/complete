# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import api, models
from odoo import fields as of
from odoo.exceptions import UserError

_DOC_MODEL = "documents.document"


def _search_linked_model_field(env, target_model: str, operator: str, value) -> list:
    if isinstance(value, bool):
        is_set = (operator == "=" and value) or (operator == "!=" and not value)
        return (
            [("res_model", "=", target_model), ("res_id", "!=", 0)]
            if is_set
            else [("res_model", "!=", target_model)]
        )
    if isinstance(value, int):
        ids = [value]
    elif hasattr(value, "__iter__") and not isinstance(value, (str, bytes)):
        ids = [int(v) for v in value if isinstance(v, int) and not isinstance(v, bool)]
    else:
        matched = env[target_model].name_search(name=str(value), operator=operator)
        ids = [pair[0] for pair in matched]
    if operator in ("not in", "!=", "not ilike", "not like"):
        return ["|", ("res_model", "!=", target_model), ("res_id", "not in", ids)]
    return [("res_model", "=", target_model), ("res_id", "in", ids)]


class HubProductDocument(models.Model):
    _inherit = _DOC_MODEL

    product_template_id = of.Many2one(
        comodel_name="product.template",
        string="Product",
        compute="_compute_linked_products",
        search="_search_product_template_id",
    )
    product_id = of.Many2one(
        comodel_name="product.product",
        string="Product Variant",
        compute="_compute_linked_products",
        search="_search_product_id",
    )

    @api.model
    def _register_deduplicated_product_folder(self) -> None:
        """Bind documents_product.document_product_folder to the single Products root folder."""
        existing_alias = self.env.ref(
            "documents_product.document_product_folder", raise_if_not_found=False
        )
        base_folder = self.env.ref("documents.document_products_folder", raise_if_not_found=False)
        if not base_folder:
            base_folder = (
                self.sudo()
                .with_context(documents_skip_audit=True)
                .create(
                    {
                        "name": "Products",
                        "type": "folder",
                        "access_internal": "view",
                        "access_via_link": "none",
                        "sequence": 20,
                        "owner_id": False,
                    }
                )
            )
        else:
            base_folder.sudo().write({"access_internal": "view"})
        if not existing_alias:
            self.env["ir.model.data"].sudo().create(
                {
                    "module": "documents_product",
                    "name": "document_product_folder",
                    "model": _DOC_MODEL,
                    "res_id": base_folder.id,
                    "noupdate": True,
                }
            )
        companies = self.env["res.company"].sudo().search([("product_folder_id", "=", False)])
        if companies:
            companies.write({"product_folder_id": base_folder.id})

    @api.depends("res_model", "res_id")
    def _compute_linked_products(self) -> None:
        Tmpl = self.env["product.template"]
        Prod = self.env["product.product"]
        for rec in self:
            if rec.res_model == "product.template" and rec.res_id:
                rec.product_template_id = Tmpl.browse(rec.res_id).exists()
                rec.product_id = Prod
            elif rec.res_model == "product.product" and rec.res_id:
                variant = Prod.browse(rec.res_id).exists()
                rec.product_id = variant
                rec.product_template_id = variant.product_tmpl_id if variant else Tmpl
            else:
                rec.product_template_id = Tmpl
                rec.product_id = Prod

    def _search_product_template_id(self, operator, value):
        return _search_linked_model_field(self.env, "product.template", operator, value)

    def _search_product_id(self, operator: str, value) -> list:
        return _search_linked_model_field(self.env, "product.product", operator, value)

    def create_product_template(self) -> dict:
        if any(rec.type != "binary" or rec.shortcut_document_id for rec in self):
            raise UserError(
                self.env._("Products can only be created from standard binary file documents.")
            )
        first = self[:1]
        base_label = (first.name or self.env._("New Product")).rsplit(".", 1)[0]
        template = (
            self.env["product.template"].with_context(no_document=True).create({"name": base_label})
        )
        image_assigned = False
        for doc in self:
            att = doc.attachment_id
            if not att:
                continue
            if not image_assigned and (att.mimetype or "").startswith("image/") and att.raw:
                template.write({"image_1920": base64.b64encode(att.raw).decode("ascii")})
                image_assigned = True
            already_bound = bool(att.res_model and (att.res_model != _DOC_MODEL or doc.res_model))
            if already_bound:
                att.sudo().with_context(no_document=True).copy(
                    {"res_model": "product.template", "res_id": template.id}
                )
            else:
                att.sudo().with_context(no_document=True).write(
                    {"res_model": "product.template", "res_id": template.id}
                )
                doc.with_context(no_document=True).write(
                    {"res_model": "product.template", "res_id": template.id}
                )
        return {
            "type": "ir.actions.act_window",
            "name": template.display_name,
            "res_model": "product.template",
            "res_id": template.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def write(self, vals):
        prev_attachments = {}
        if "attachment_id" in vals and vals["attachment_id"] and "product.document" in self.env:
            prev_attachments = {
                doc.id: doc.attachment_id.id
                for doc in self
                if doc.attachment_id and doc.res_model in ("product.template", "product.product")
            }
        outcome = super().write(vals)
        if prev_attachments:
            ProdDoc = self.env["product.document"].sudo()
            for doc in self:
                old_att_id = prev_attachments.get(doc.id)
                new_att_id = doc.attachment_id.id
                if old_att_id and new_att_id and old_att_id != new_att_id:
                    linked = ProdDoc.search([("ir_attachment_id", "=", old_att_id)])
                    if linked:
                        linked.with_context(no_document=True).write(
                            {"ir_attachment_id": new_att_id}
                        )
        return outcome
