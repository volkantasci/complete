# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import float_is_zero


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

    @api.depends(
        "planning_slot_id",
        "order_line.planning_slot_id",
        "company_id.anglo_saxon_accounting",
        "order_line.price_unit",
        "order_line.qty_delivered",
        "order_line.qty_invoiced",
        "order_line.product_uom_qty",
    )
    def _compute_invoice_status(self):
        super()._compute_invoice_status()
        for order in self:
            if order.state != "sale" or order.invoice_status in ("invoiced", "upselling"):
                continue
            if order.company_id.anglo_saxon_accounting:
                continue
            if not self._fsm_material_feature_enabled():
                continue
            slots = order.planning_slot_id | order.order_line.planning_slot_id
            if not slots:
                continue
            order_lines = order.order_line.filtered(lambda line: not line.display_type)
            material_lines = self.env["sale.order.line"]
            for slot in slots:
                material_lines |= slot._get_material_sale_lines(order)
            if not material_lines:
                continue
            precision = self.env["decimal.precision"].precision_get("Product Price")
            all_done = True
            for line in order_lines:
                if line.invoice_status == "invoiced":
                    continue
                if (
                    line in material_lines
                    and line.invoice_status == "no"
                    and float_is_zero(line.price_unit, precision_digits=precision)
                ):
                    continue
                all_done = False
                break
            if all_done:
                order.invoice_status = "invoiced"

    def _fsm_material_feature_enabled(self):
        group = self.env.ref(
            "planning.group_field_service_allow_material", raise_if_not_found=False
        )
        if not group:
            return False
        group_sudo = group.sudo()
        user_group = self.env.ref("base.group_user", raise_if_not_found=False)
        if user_group and group_sudo in user_group.sudo().implied_ids:
            return True
        if group_sudo in self.env.user.sudo().group_ids:
            return True
        return bool(group_sudo.all_user_ids)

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
