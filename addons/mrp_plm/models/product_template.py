# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class PlmProductTemplate(models.Model):
    _inherit = "product.template"

    version = fields.Integer(
        string="Version", default=1, copy=False, aggregator=False,
        help="Current engineering version number of this product.",
    )
    eco_ids = fields.One2many(
        comodel_name="mrp.eco", inverse_name="product_tmpl_id", string="ECOs",
    )
    eco_count = fields.Integer(
        string="ECO Count", compute="_compute_eco_count",
    )
    version_count = fields.Integer(
        string="Versions Count", compute="_compute_version_count",
    )

    def _compute_eco_count(self) -> None:
        grouped = dict(
            self.env["mrp.eco"]._read_group(
                domain=[("product_tmpl_id", "in", self.ids)],
                groupby=["product_tmpl_id"],
                aggregates=["__count"],
            )
        )
        for tmpl in self:
            tmpl.eco_count = grouped.get(tmpl, 0)

    def _get_version_products(self):
        """Bidirectional BFS across mrp.bom.previous_bom_id links (including archived BoMs)."""
        self.ensure_one()
        bom_model = self.env["mrp.bom"].sudo().with_context(active_test=False)
        seed_boms = bom_model.search([("product_tmpl_id", "=", self.id)])
        if not seed_boms:
            return self

        visited_bom_ids = set(seed_boms.ids)
        frontier = list(seed_boms.ids)
        product_tmpl_ids = {self.id}

        while frontier:
            current_boms = bom_model.browse(frontier)
            next_ids = set()
            for bom in current_boms:
                if bom.product_tmpl_id:
                    product_tmpl_ids.add(bom.product_tmpl_id.id)
                if bom.previous_bom_id and bom.previous_bom_id.id not in visited_bom_ids:
                    next_ids.add(bom.previous_bom_id.id)

            children = bom_model.search([("previous_bom_id", "in", frontier)])
            for child in children:
                if child.product_tmpl_id:
                    product_tmpl_ids.add(child.product_tmpl_id.id)
                if child.id not in visited_bom_ids:
                    next_ids.add(child.id)

            visited_bom_ids.update(next_ids)
            frontier = list(next_ids)

        return self.env["product.template"].browse(sorted(product_tmpl_ids))

    def _compute_version_count(self) -> None:
        for tmpl in self:
            tmpl.version_count = len(tmpl._get_version_products())

    def mrp_eco_action_product_tmpl(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "target": "current",
            "name": self.env._("Engineering Change Orders"),
            "res_model": "mrp.eco",
            "view_mode": "kanban,list,calendar,pivot,graph,form,activity",
            "domain": [("product_tmpl_id", "=", self.id)],
            "context": {"default_product_tmpl_id": self.id},
        }

    def action_open_product_versions(self) -> dict:
        self.ensure_one()
        version_products = self._get_version_products()
        return {
            "type": "ir.actions.act_window", "target": "current",
            "name": self.env._("Product Versions"),
            "res_model": "product.template",
            "view_mode": "list,kanban,form",
            "domain": [("id", "in", version_products.ids)],
        }


class ProductProduct(models.Model):
    _inherit = "product.product"

    def mrp_eco_action_product_tmpl(self) -> dict:
        self.ensure_one()
        return self.product_tmpl_id.mrp_eco_action_product_tmpl()

    def action_open_product_versions(self) -> dict:
        self.ensure_one()
        return self.product_tmpl_id.action_open_product_versions()
