# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SalePlanningSlot(models.Model):
    _inherit = "planning.slot"

    sale_line_id = fields.Many2one(
        "sale.order.line",
        string="Sales Order Item",
        index=True,
        ondelete="cascade",
        group_expand="_expand_sale_line_grouping",
        falsy_value_label="Non-Billable",
        help="Sales order line this shift contributes to. An unscheduled "
        "shift linked here carries the line's remaining sold hours.",
    )
    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        related="sale_line_id.order_id",
        store=True,
        index=True,
    )
    sale_order_state = fields.Selection(
        related="sale_order_id.state",
        string="Order Status",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        compute="_compute_sale_partner_id",
        search="_search_sale_partner_id",
    )
    role_product_ids = fields.Many2many(
        "product.template",
        string="Role Services",
        compute="_compute_role_product_ids",
    )
    sale_line_plannable = fields.Boolean(
        string="Sales Order Item Plannable",
        compute="_compute_sale_line_plannable",
    )
    role_ids = fields.Many2many(
        "planning.role",
        string="Roles",
        compute="_compute_role_ids",
        search="_search_role_ids",
    )

    def _expand_sale_line_grouping(self, sale_lines, domain):
        """Expand sales order items for the Schedule by Sales Order Gantt."""
        if not self.env.context.get("planning_expand_sale_line_id"):
            return sale_lines
        plannable = self.env["sale.order.line"].sudo().search([
            ("order_id.state", "=", "sale"),
            ("product_id.planning_enabled", "=", True),
        ])
        return (sale_lines | plannable).sorted(
            key=lambda line: (line.order_id.name or "", line.id)
        )

    @api.depends("sale_order_id.partner_id")
    def _compute_sale_partner_id(self):
        for shift in self:
            shift.partner_id = shift.sale_order_id.partner_id

    def _search_sale_partner_id(self, operator, value):
        orders = self.env["sale.order"].search([("partner_id", operator, value)])
        return [("sale_order_id", "in", orders.ids)]

    @api.depends("role_id")
    def _compute_role_product_ids(self) -> None:
        for slot in self:
            slot.role_product_ids = (
                slot.role_id.product_ids if slot.role_id
                else self.env["product.template"]
            )

    @api.depends("sale_line_id", "sale_line_id.product_id.planning_enabled")
    def _compute_sale_line_plannable(self):
        for shift in self:
            shift.sale_line_plannable = bool(
                shift.sale_line_id.product_id.planning_enabled
            )

    @api.depends("role_id")
    def _compute_role_ids(self):
        for slot in self:
            slot.role_ids = slot.role_id if slot.role_id else self.env["planning.role"]

    def _search_role_ids(self, operator, value) -> list:
        return [("role_id", operator, value)]

    def _compute_role_id(self):
        """Default the role from the linked line's product (W3)."""
        for slot in self:
            if slot.sale_line_id and not slot.role_id:
                role = slot.sale_line_id.product_id.planning_role_id
                if role:
                    slot.role_id = role

    # ------------------------------------------------------------------
    # CRUD: single unscheduled remainder invariant (R13)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        self._check_duplicate_unscheduled_create(vals_list)
        slots = super().create(vals_list)
        linked = slots.filtered("sale_line_id")
        if linked:
            linked._compute_role_id()
            linked.mapped("sale_line_id")._maintain_single_remainder()
        return slots

    def _check_duplicate_unscheduled_create(self, vals_list):
        """Reject a second unscheduled shift for the same sales order item."""
        if self.env.context.get("planning_merge_unscheduled"):
            return
        for vals in vals_list:
            sale_line_id = vals.get("sale_line_id")
            if not sale_line_id or vals.get("start_datetime") or vals.get("end_datetime"):
                continue
            line = self.env["sale.order.line"].browse(sale_line_id).exists()
            if not line:
                continue
            existing = line.planning_slot_ids.filtered(
                lambda shift: not (shift.start_datetime and shift.end_datetime)
            )
            if existing:
                raise ValidationError(_(
                    "Only one unscheduled shift can be linked to sales order "
                    "item %s. Unschedule the existing shift from the Gantt or "
                    "the Calendar, or remove the link on the extra shift "
                    "first.",
                    line.display_name,
                ))

    def write(self, vals):
        self._check_manual_unschedule(vals)
        res = super().write(vals)
        if "sale_line_id" in vals:
            self._compute_role_id()
        if {"sale_line_id", "start_datetime", "end_datetime", "allocated_hours"} & set(
            vals
        ):
            lines = self.filtered("sale_line_id").mapped("sale_line_id")
            if lines:
                lines.with_context(
                    planning_sale_post_process=True
                )._maintain_single_remainder()
        return res

    def _check_manual_unschedule(self, vals):
        """Reject clearing the dates when the line already has an open shift."""
        if self.env.context.get("planning_merge_unscheduled"):
            return
        clears_dates = any(
            not vals.get(name)
            for name in ("start_datetime", "end_datetime")
            if name in vals
        )
        if not clears_dates:
            return
        for slot in self.filtered("sale_line_id"):
            others = slot.sale_line_id.planning_slot_ids.filtered(
                lambda other, cur=slot: other.id != cur.id
                and not (other.start_datetime and other.end_datetime)
            )
            if others:
                raise ValidationError(_(
                    "Only one unscheduled shift can be linked to sales order "
                    "item %s. Unschedule the existing shift from the Gantt or "
                    "the Calendar, or remove the link on the extra shift "
                    "first.",
                    slot.sale_line_id.display_name,
                ))

    def _eval_alloc_hours(self):
        """Carry the line's remaining sold hours on unscheduled sale shifts."""
        if not self.env.context.get("planning_keep_allocated_hours"):
            for slot in self.filtered(
                lambda slot: slot.sale_line_id
                and not (slot.start_datetime and slot.end_datetime)
            ):
                line = slot.sale_line_id
                remaining = max(
                    line.planning_hours_to_plan - line.planning_hours_planned, 0.0
                )
                slot.allocated_hours = round(remaining, 2)
        super()._eval_alloc_hours()

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        sale_line_id = res.get("sale_line_id") or self.env.context.get(
            "default_sale_line_id"
        )
        if sale_line_id:
            line = self.env["sale.order.line"].browse(sale_line_id).exists()
            if line and line.planning_hours_to_plan:
                remaining = max(
                    line.planning_hours_to_plan - line.planning_hours_planned, 0.0
                )
                start = res.get("start_datetime")
                end = res.get("end_datetime")
                if remaining > 0 and start and end:
                    start_dt = fields.Datetime.to_datetime(start)
                    end_dt = fields.Datetime.to_datetime(end)
                    max_end = start_dt + timedelta(hours=remaining)
                    if end_dt > max_end:
                        res["end_datetime"] = fields.Datetime.to_string(max_end)
        return res

    # ------------------------------------------------------------------
    # Actions & Auto Plan (W3, A15)
    # ------------------------------------------------------------------
    def action_view_sale_order(self):
        """Open the linked sales order (shift form stat button)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Sales Order"),
            "res_model": "sale.order",
            "res_id": self.sale_order_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_unschedule(self) -> bool:
        """Unschedule shifts, merging sale remainders onto one open shift."""
        lines = self.filtered("sale_line_id").mapped("sale_line_id")
        self = self.with_context(planning_merge_unscheduled=True)
        res = super().action_unschedule()
        if lines:
            lines._maintain_single_remainder()
        return res

    def auto_plan_id(self):
        """Form Auto Plan: blocked for shifts of cancelled sales orders."""
        if any(slot.sale_order_state == "cancel" for slot in self):
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "message": _(
                        "This shift is linked to a cancelled sales order, so it "
                        "cannot be auto-planned. Update the order link or "
                        "unschedule the shift."
                    ),
                    "sticky": False,
                },
            }
        return super().auto_plan_id()

    def _get_employee_to_assign_priority_list(self) -> list[str]:
        """Auto-plan candidate priorities for order-linked shifts (W3).

        Downstream modules such as ``sale_project_forecast`` insert additional
        keys (e.g. ``task_assignee``) right after ``previous_slot``.
        """
        return ["previous_slot", "closest_so_line_slot", "default_role", "roles"]

    def _get_employee_per_priority(self, priority, slot, all_resources):
        """Candidate resources for one priority key; hook for downstream modules."""
        # R33: candidates resolve to resources of the shift's company; employee reads go
        # through elevated access or public employees so planning managers without HR
        # rights can run Auto Plan.
        company_resources = all_resources.filtered(
            lambda r: r.company_id == slot.company_id or not r.company_id
        )
        if priority == "previous_slot":
            previous = self.search([
                ("sale_line_id", "=", slot.sale_line_id.id),
                ("id", "!=", slot.id),
                ("resource_ids", "!=", False),
            ], order="start_datetime desc, id desc", limit=1)
            if not previous:
                return self.env["resource.resource"]
            # Read the previous shift's resource employees with elevated access.
            employees = previous.sudo().resource_ids.sudo().mapped("employee_id")
            candidates = employees.sudo().mapped("resource_id") | previous.resource_ids
            return candidates & company_resources
        if priority == "closest_so_line_slot":
            line = slot.sale_line_id
            other_lines = self.env["sale.order.line"].search([
                ("product_id", "=", line.product_id.id),
                ("order_id.partner_id", "=", line.order_id.partner_id.id),
                ("id", "!=", line.id),
            ])
            recent = self.search([
                ("sale_line_id", "in", other_lines.ids),
                ("resource_ids", "!=", False),
            ], order="start_datetime desc, id desc", limit=5)
            # Return the public employees of the closest shifts as resources.
            public_emps = recent.sudo().mapped("employee_public_ids")
            return public_emps.sudo().mapped("resource_id") & company_resources
        if priority == "default_role":
            return company_resources.filtered(
                lambda resource: slot.role_id
                and resource.default_role_id == slot.role_id
            )
        if priority == "roles":
            if slot.role_id and slot.role_id.resource_ids:
                return company_resources.filtered(
                    lambda resource: slot.role_id in resource.role_ids
                )
            return company_resources.filtered(
                lambda resource: resource.resource_type == "user" and bool(resource.role_ids)
            )
        return self.env["resource.resource"]

    def _sale_auto_plan_slots(self, slots):
        """Assign open order-linked shifts using the sales priority list."""
        rollback_map = {}
        all_resources = self.env["resource.resource"].sudo().search([
            ("active", "=", True),
            ("company_id", "in", self.env.companies.ids + [False]),
        ])
        for slot in slots:
            chosen = None
            for priority in self._get_employee_to_assign_priority_list():
                for candidate in self._get_employee_per_priority(
                    priority, slot, all_resources
                ):
                    if self._filter_available_resource_ids(
                        candidate,
                        slot.start_datetime,
                        slot.end_datetime,
                        slot.allocated_percentage or 100.0,
                        exclude_slot_id=slot.id,
                        allocated_hours=slot.allocated_hours or None,
                    ):
                        chosen = candidate
                        break
                if chosen:
                    break
            if chosen:
                rollback_map[str(slot.id)] = {
                    "allocated_hours": slot.allocated_hours,
                    "allocated_percentage": slot.allocated_percentage,
                    "state": slot.state,
                }
                res_ids = [chosen.id] + chosen.get_materials_assigned_to_human_resources()
                slot.with_context(
                    planning_keep_allocated_hours=True,
                    add_materials_assigned_to_employees=False,
                ).write({"resource_ids": [(6, 0, list(dict.fromkeys(res_ids)))]})
        return rollback_map

    @api.model
    def auto_plan_ids(self, view_domain=None):
        """Auto-plan dated open shifts; order-linked shifts use the sale list."""
        dom = list(view_domain or []) + [
            ("resource_ids", "=", False),
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
            ("company_id", "in", self.env.companies.ids),
        ]
        slots = self.search(dom, order="start_datetime asc, id asc")
        sale_slots = slots.filtered(lambda slot: slot.sale_line_id)
        other_slots = slots - sale_slots
        rollback_map = {}
        if sale_slots:
            rollback_map.update(self._sale_auto_plan_slots(sale_slots))
        if other_slots:
            rollback_map.update(other_slots._auto_plan_slots())
        return {
            "assigned_ids": [int(key) for key in rollback_map],
            "rollback_map": rollback_map,
        }

    # ------------------------------------------------------------------
    # Copy Capping (R14)
    # ------------------------------------------------------------------
    def copy(self, default=None):
        """Copy a shift, capping the sale link to the line's remaining hours."""
        self.ensure_one()
        if not self.sale_line_id:
            return super().copy(default)
        remaining_by_line = self._init_remaining_hours_to_plan()
        vals = self._update_remaining_hours_to_plan_and_values(
            remaining_by_line, default
        )
        return super().copy(vals)

    def _init_remaining_hours_to_plan(self):
        """Snapshot the remaining unscheduled hours per linked sale line."""
        remaining_by_line = {}
        for slot in self:
            line = slot.sale_line_id
            if line:
                remaining_by_line[line.id] = max(
                    line.planning_hours_to_plan - line.planning_hours_planned, 0.0
                )
        return remaining_by_line

    def _update_remaining_hours_to_plan_and_values(self, remaining_by_line, vals=None):
        """Drop the sale link from copy values once the sold hours are spent."""
        vals = dict(vals or {})
        line_id = vals.get("sale_line_id") or (
            self.sale_line_id.id if self.sale_line_id else False
        )
        if line_id and remaining_by_line.get(line_id, 0.0) <= 0.0:
            vals["sale_line_id"] = False
        return vals

    # ------------------------------------------------------------------
    # Gantt Progress Bars (A24)
    # ------------------------------------------------------------------
    def _gantt_progress_bar_group_by_field(self, group_field):
        """Sale-planning Gantt groupings that carry their own progress bar."""
        return group_field == "sale_line_id"

    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        """Add the sold-hours capacity bar for the Sales Order Item grouping."""
        if group_field == "sale_line_id":
            return self._gantt_progress_bar_sale_line_id(
                record_ids, period_start, period_stop
            )
        return super()._gantt_progress_bar(
            group_field, record_ids, period_start, period_stop
        )

    def _gantt_progress_bar_sale_line_id(self, record_ids, period_start, period_stop):
        """Bars comparing planned shift hours against sold hours per line."""
        if not record_ids or not period_start or not period_stop:
            return {}
        lines = self.env["sale.order.line"].sudo().browse(record_ids).exists()
        bars = {}
        for line in lines:
            slots = self.search([
                ("sale_line_id", "=", line.id),
                ("start_datetime", "<=", period_stop),
                ("end_datetime", ">=", period_start),
                ("start_datetime", "!=", False),
                ("end_datetime", "!=", False),
                ("company_id", "in", self.env.companies.ids),
            ])
            planned = sum(slots.mapped("allocated_hours"))
            bars[line.id] = {
                "value": round(planned, 2),
                "max_value": round(line.planning_hours_to_plan, 2),
            }
        return bars
