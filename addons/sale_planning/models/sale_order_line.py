# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    planning_slot_ids = fields.One2many(
        "planning.slot",
        "sale_line_id",
        string="Planning Shifts",
    )
    planning_hours_planned = fields.Float(
        string="Planned Hours",
        compute="_compute_planning_hours_planned",
        store=True,
        compute_sudo=True,
    )
    planning_hours_to_plan = fields.Float(
        string="Hours To Plan",
        compute="_compute_planning_hours_to_plan",
        store=True,
        compute_sudo=True,
        help="Sold hours converted to hours, used to plan the service.",
    )

    @api.depends(
        "planning_slot_ids.allocated_hours",
        "planning_slot_ids.start_datetime",
        "planning_slot_ids.end_datetime",
    )
    def _compute_planning_hours_planned(self) -> None:
        for line in self:
            dated = line.planning_slot_ids.filtered(
                lambda slot: slot.start_datetime and slot.end_datetime
            )
            line.planning_hours_planned = sum(dated.mapped("allocated_hours"))

    @api.depends(
        "product_uom_qty",
        "product_uom_id",
        "product_id.planning_enabled",
        "planning_slot_ids",
    )
    def _compute_planning_hours_to_plan(self) -> None:
        hour_uom = self.env.ref("uom.product_uom_hour", raise_if_not_found=False)
        time_categ = self.env.ref("uom.uom_categ_time", raise_if_not_found=False)
        for sol in self:
            if not (sol.product_id.planning_enabled or sol.planning_slot_ids):
                sol.planning_hours_to_plan = 0.0
                continue
            uom = sol.product_uom_id
            convertible = (
                uom and time_categ
                and uom.category_id == time_categ
                and hour_uom
            )
            # Hour and Unit measures map one to one (R12).
            hours = (
                uom._compute_quantity(sol.product_uom_qty, hour_uom)
                if convertible
                else sol.product_uom_qty
            )
            sol.planning_hours_to_plan = hours

    @api.depends(
        "order_partner_id",
        "order_id",
        "product_id",
        "planning_hours_to_plan",
        "planning_hours_planned",
    )
    @api.depends_context("with_planning_remaining_hours")
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get("with_planning_remaining_hours"):
            for line in self:
                remaining = max(
                    line.planning_hours_to_plan - line.planning_hours_planned, 0.0
                )
                if remaining:
                    line.display_name = f"{line.display_name} ({remaining:g}h remaining)"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if self.env.context.get("generate_planning_slot", True):
            # A line added directly to a confirmed order becomes schedulable
            # right away (W3).
            confirmed = lines.filtered(
                lambda line: not line.display_type and line.order_id.state == "sale"
            )
            if confirmed:
                confirmed.sudo()._create_unscheduled_shifts()
        return lines

    def write(self, vals):
        res = super().write(vals)
        watched = {
            "product_uom_qty",
            "product_uom_id",
            "product_id",
            "planning_slot_ids",
        }
        if watched & set(vals):
            self._maintain_single_remainder()
        return res

    def _needs_unscheduled_shift(self):
        """Whether this line must spawn an unscheduled remainder shift (W3)."""
        self.ensure_one()
        if self.display_type or self.order_id.state != "sale":
            return False
        if not self.product_id.planning_enabled:
            return False
        if self.planning_hours_to_plan - self.planning_hours_planned <= 0:
            return False
        return not self.planning_slot_ids.filtered(
            lambda shift: not (shift.start_datetime and shift.end_datetime)
        )

    def _planning_slot_values(self) -> dict:
        """Create values for this line's unscheduled remainder shift."""
        self.ensure_one()
        remaining = max(self.planning_hours_to_plan - self.planning_hours_planned, 0.0)
        return {
            "sale_line_id": self.id,
            "role_id": self.product_id.planning_role_id.id or False,
            "company_id": self.company_id.id,
            "allocated_hours": round(remaining, 2),
            "start_datetime": False,
            "end_datetime": False,
        }

    def _build_unscheduled_shift_vals(self):
        """One unscheduled-shift values dict per plannable line of ``self``."""
        return [
            line._planning_slot_values()
            for line in self
            if line._needs_unscheduled_shift()
        ]

    def _create_unscheduled_shifts(self):
        """Entry point: create the unscheduled remainder shifts (R12/R13)."""
        vals_list = self._build_unscheduled_shift_vals()
        if not vals_list:
            return self.env["planning.slot"]
        return self.env["planning.slot"].sudo().create(vals_list)

    def _maintain_single_remainder(self):
        """Keep the single unscheduled remainder shift of each line (R13).

        - Merges duplicate unscheduled shifts when the caller allows it, and
          otherwise rejects a second manual unscheduled shift for the same
          plannable sales order line.
        - Refreshes the remainder's allocated hours to the unscheduled sold
          hours, and deletes it once nothing is left to plan.
        """
        for line in self:
            undated = line.planning_slot_ids.filtered(
                lambda shift: not (shift.start_datetime and shift.end_datetime)
            )
            if len(undated) > 1:
                if self.env.context.get("planning_merge_unscheduled"):
                    keeper = undated.sorted(key=lambda slot: slot.id)[:1]
                    (undated - keeper).unlink()
                    undated = keeper
                else:
                    raise ValidationError(_(
                        "Only one unscheduled shift can be linked to sales "
                        "order item %s. Unschedule the existing shift from the "
                        "Gantt or the Calendar, or remove the link on the extra "
                        "shift first.",
                        line.display_name,
                    ))
            remaining = max(
                line.planning_hours_to_plan - line.planning_hours_planned, 0.0
            )
            if not undated:
                continue
            if remaining <= 0.0:
                undated.unlink()
            else:
                keeper = undated.sorted(key=lambda slot: slot.id)[:1]
                if abs(keeper.allocated_hours - remaining) > 1e-9:
                    keeper.with_context(planning_keep_allocated_hours=True).write(
                        {"allocated_hours": round(remaining, 2)}
                    )