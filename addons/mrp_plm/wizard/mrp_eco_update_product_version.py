# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import api, fields, models


class MrpEcoUpdateProductVersion(models.TransientModel):
    _name = "mrp.eco.update.product.version"
    _description = "Update Product and BoM Versions"

    eco_id = fields.Many2one(
        comodel_name="mrp.eco",
        string="ECO",
        required=True,
        readonly=True,
    )
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Product",
        readonly=True,
    )
    bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Bill of Materials",
        readonly=True,
    )
    used_in_product_tmpl_ids = fields.Many2many(
        comodel_name="product.template",
        string="Parent Products",
        readonly=True,
    )
    used_in_bom_ids = fields.Many2many(
        comodel_name="mrp.bom",
        string="Parent BoMs",
        readonly=True,
    )

    update_product_version = fields.Boolean(
        string="Update Product Version",
        default=True,
    )
    update_bom_version = fields.Boolean(
        string="Update BoM Version",
        default=False,
    )
    update_used_in_product_versions = fields.Boolean(
        string="Update Parent Product Versions",
        default=False,
    )
    update_used_in_bom_versions = fields.Boolean(
        string="Update Parent BoM Versions",
        default=False,
    )

    product_version_label = fields.Char(string="Product Label", readonly=True)
    bom_version_label = fields.Char(string="BoM Label", readonly=True)
    used_in_product_versions_label = fields.Char(string="Parent Products Label", readonly=True)
    used_in_bom_versions_label = fields.Char(string="Parent BoMs Label", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if "update_bom_version" not in item:
                item["update_bom_version"] = bool(item.get("bom_id"))
            prepared.append(item)
        wizards = super().create(prepared)
        for wiz in wizards:
            labels = {}
            if wiz.product_tmpl_id:
                cur_v = wiz.product_tmpl_id.version
                labels["product_version_label"] = self.env._(
                    "Product %(name)s: %(old)s \u2192 %(new)s",
                    name=wiz.product_tmpl_id.display_name,
                    old=cur_v,
                    new=cur_v + 1,
                )
            if wiz.bom_id:
                cur_bv = wiz.bom_id.version
                labels["bom_version_label"] = self.env._(
                    "Bill of Materials: %(old)s \u2192 %(new)s",
                    old=cur_bv,
                    new=cur_bv + 1,
                )
            p_count = len(wiz.used_in_product_tmpl_ids)
            if p_count == 1:
                labels["used_in_product_versions_label"] = self.env._(
                    "The 1 product using this product"
                )
            elif p_count > 1:
                labels["used_in_product_versions_label"] = self.env._(
                    "The %(count)s products using this product",
                    count=p_count,
                )
            b_count = len(wiz.used_in_bom_ids)
            if b_count == 1:
                labels["used_in_bom_versions_label"] = self.env._(
                    "The 1 BoM using this product"
                )
            elif b_count > 1:
                labels["used_in_bom_versions_label"] = self.env._(
                    "The %(count)s BoMs using this product",
                    count=b_count,
                )
            if labels:
                wiz.write(labels)
        return wizards

    def _log_version_update(self, eco, record, old_ver, new_ver, kind_label):
        eco_link = Markup(
            '<a href="#" data-oe-model="mrp.eco" data-oe-id="%(id)s">%(name)s</a>'
        ) % {"id": eco.id, "name": eco.name}
        body = Markup(
            "<strong>%(kind)s version updated via %(link)s</strong>"
            "<br/>V%(old)s \u2192 V%(new)s"
        ) % {
            "kind": kind_label,
            "link": eco_link,
            "old": old_ver,
            "new": new_ver,
        }
        record.message_post(body=body)

    def action_apply(self):
        self.ensure_one()
        eco = self.eco_id
        summary_lines = []

        if self.update_product_version and self.product_tmpl_id:
            old_v = self.product_tmpl_id.version
            new_v = old_v + 1
            self.product_tmpl_id.version = new_v
            self._log_version_update(
                eco, self.product_tmpl_id, old_v, new_v, self.env._("Product")
            )
            summary_lines.append(
                self.env._("Product incremented to V%(ver)s.", ver=new_v)
            )

        if self.update_bom_version and self.bom_id:
            old_bv = self.bom_id.version
            new_bv = old_bv + 1
            self.bom_id.with_context(plm_skip_rebase=True).version = new_bv
            self._log_version_update(
                eco, self.bom_id, old_bv, new_bv, self.env._("BoM")
            )
            summary_lines.append(
                self.env._("Bill of Materials incremented to V%(ver)s.", ver=new_bv)
            )

        if self.update_used_in_product_versions and self.used_in_product_tmpl_ids:
            for parent_tmpl in self.used_in_product_tmpl_ids:
                old_pv = parent_tmpl.version
                new_pv = old_pv + 1
                parent_tmpl.version = new_pv
                self._log_version_update(
                    eco, parent_tmpl, old_pv, new_pv, self.env._("Product")
                )
            summary_lines.append(
                self.env._(
                    "Parent product versions incremented (%(count)s).",
                    count=len(self.used_in_product_tmpl_ids),
                )
            )

        if self.update_used_in_bom_versions and self.used_in_bom_ids:
            for parent_bom in self.used_in_bom_ids:
                old_pbv = parent_bom.version
                new_pbv = old_pbv + 1
                parent_bom.with_context(plm_skip_rebase=True).version = new_pbv
                self._log_version_update(
                    eco, parent_bom, old_pbv, new_pbv, self.env._("BoM")
                )
            summary_lines.append(
                self.env._(
                    "Parent BoM versions incremented (%(count)s).",
                    count=len(self.used_in_bom_ids),
                )
            )

        if summary_lines:
            eco_body = Markup("<br/>").join(
                Markup("<strong>%s</strong>") % line for line in summary_lines
            )
            eco.message_post(body=eco_body)

        return eco.action_apply()
