# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    planning_hours_planned = fields.Float(
        string="Planned Hours",
        compute="_compute_planning_hours",
        help="Hours already covered by scheduled shifts on this order's "
        "plannable service lines.",
    )
    planning_hours_to_plan = fields.Float(
        string="Hours To Plan",
        compute="_compute_planning_hours",
        help="Remaining sold hours that still need a scheduled shift.",
    )
    planning_first_sale_line_id = fields.Many2one(
        "sale.order.line",
        string="First Planning Line",
        compute="_compute_planning_first_sale_line_id",
    )
    planning_initial_date = fields.Date(
        string="Initial Planning Date",
        compute="_compute_planning_initial_date",
    )

    @api.depends(
        "order_line.planning_hours_planned", "order_line.planning_hours_to_plan"
    )
    def _compute_planning_hours(self) -> None:
        for order in self:
            planned = 0.0
            to_plan = 0.0
            for line in order.order_line:
                planned += line.planning_hours_planned
                to_plan += max(
                    line.planning_hours_to_plan - line.planning_hours_planned, 0.0
                )
            order.planning_hours_planned = planned
            order.planning_hours_to_plan = to_plan

    @api.depends(
        "order_line.planning_hours_to_plan", "order_line.planning_hours_planned"
    )
    def _compute_planning_first_sale_line_id(self) -> None:
        for order in self:
            order.planning_first_sale_line_id = order.order_line.filtered(
                lambda line: line.planning_hours_to_plan or line.planning_hours_planned
            )[:1]

    @api.depends("order_line.planning_slot_ids.start_datetime")
    def _compute_planning_initial_date(self) -> None:
        for order in self:
            starts = order.order_line.planning_slot_ids.filtered(
                "start_datetime"
            ).mapped("start_datetime")
            order.planning_initial_date = min(starts).date() if starts else False

    @api.depends("name", "partner_id", "client_order_ref")
    @api.depends_context(
        "sale_show_partner_name", "formatted_display_name", "sale_show_commercial_partner"
    )
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get("sale_show_commercial_partner"):
            for order in self:
                partner = order.partner_id.commercial_partner_id or order.partner_id
                if partner.name:
                    order.display_name = f"{order.name} - {partner.name}"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        slot_id = self.env.context.get("create_for_planning_slot_id")
        if slot_id:
            slot = self.env["planning.slot"].sudo().browse(slot_id).exists()
            if slot:
                res["origin"] = _("Planning shift #%s", slot.id)
        return res

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        if self.env.context.get("create_for_planning_slot_id"):
            # An order drafted from a planning shift dialog is confirmed right
            # away so the planner can schedule it, but shift generation stays
            # off: the source shift already represents the work to plan.
            orders.with_context(generate_planning_slot=False).action_confirm()
        return orders

    def _action_confirm(self):
        res = super()._action_confirm()
        if self.env.context.get("generate_planning_slot", True):
            self.order_line.sudo()._create_unscheduled_shifts()
        return res

    def _action_cancel(self):
        res = super()._action_cancel()
        self.sudo()._remove_open_shifts()
        return res

    def _remove_open_shifts(self):
        """Delete the shifts of this order that no employee is scheduled on.

        Cancellation removes unscheduled remainder shifts and open (unassigned)
        shifts; shifts already scheduled for employees are kept and flagged by
        their cancelled order status (A15).
        """
        slots = self.mapped("order_line.planning_slot_ids")
        scheduled = slots.filtered(
            lambda slot: slot.start_datetime and slot.end_datetime and slot.employee_ids
        )
        (slots - scheduled).unlink()

    @api.constrains("company_id")
    def _check_company_id(self):
        for order in self:
            foreign = order.order_line.planning_slot_ids.filtered(
                lambda slot, order=order: slot.company_id
                and slot.company_id != order.company_id
            )
            if foreign:
                raise UserError(_(
                    "You cannot change the company of %s while planning shifts "
                    "linked to its sales order items belong to another company. "
                    "Align or reassign those shifts first.",
                    order.display_name,
                ))

    def action_view_planning(self) -> dict:
        """Open the order's planning shifts (To Plan / Planned stat buttons)."""
        self.ensure_one()
        context = dict(self.env.context)
        if context.get("planning_to_plan"):
            context.setdefault("search_default_group_by_role", 1)
            context.setdefault("planning_expand_role", 1)
        else:
            context.setdefault("search_default_group_by_sale_line_id", 1)
            context.setdefault("planning_expand_sale_line_id", 1)
        context.setdefault("sale_show_commercial_partner", 1)
        return {
            "type": "ir.actions.act_window",
            "name": _("Planning"),
            "res_model": "planning.slot",
            "view_mode": "gantt,calendar,list,form",
            "domain": [("sale_order_id", "=", self.id)],
            "context": context,
            "target": "current",
        }