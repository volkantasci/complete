# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class FieldServiceQuotationOrder(models.Model):
    _inherit = "sale.order"

    planning_slot_id = fields.Many2one(  # linked shift
        "planning.slot",
        string="Intervention",
        index="btree_not_null",
        ondelete="set null",
    )
    intervention_count = fields.Integer(
        string="Interventions", compute="_compute_intervention_count"
    )
    completed_intervention_count = fields.Integer(
        string="Completed Interventions", compute="_compute_intervention_count"
    )

    def _get_linked_interventions(self):
        self.ensure_one()
        slots = self.planning_slot_id | self.order_line.planning_slot_id
        return slots.exists()

    @api.depends("planning_slot_id", "order_line.planning_slot_id")
    def _compute_intervention_count(self):  # link counts
        for order in self:
            slots = order._get_linked_interventions()
            order.intervention_count = len(slots)
            order.completed_intervention_count = len(
                slots.filtered(lambda s: s.state == "4_completed")
            )

    @api.readonly
    def action_add_from_catalog(self):
        return super().action_add_from_catalog()  # catalog add

    def _show_prices(self):
        return True

    def _get_product_catalog_record_lines(self, product_ids, child_field="order_line", **kwargs):
        lines = super()._get_product_catalog_record_lines(product_ids, child_field, **kwargs)
        extra = self.order_line.filtered(
            lambda line: (
                line.planning_slot_id
                and line.product_id.id in product_ids
                and hasattr(line, "_consider_in_catalog")
            )
        )
        merged = {product: product_lines for product, product_lines in lines.items()}
        for product, product_lines in extra.grouped("product_id").items():
            merged[product] = merged.get(product, self.env["sale.order.line"]) | product_lines
        return merged

    def _compute_invoice_status(self):
        return super()._compute_invoice_status()

    def action_view_interventions(self):  # open linked shifts
        self.ensure_one()
        slots = self._get_linked_interventions()
        action = {
            "type": "ir.actions.act_window",
            "name": "Interventions",
            "res_model": "planning.slot",
            "view_mode": "list,kanban,form",
            "domain": [("id", "in", slots.ids)],
        }
        if len(slots) == 1:
            action.update({"view_mode": "form", "res_id": slots.id})
        return action
