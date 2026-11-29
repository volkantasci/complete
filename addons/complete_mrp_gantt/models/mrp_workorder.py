# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models


class MrpWorkorder(models.Model):
    _inherit = "mrp.workorder"

    gantt_overlap_count = fields.Integer(
        string="Work Center Overlaps",
        compute="_compute_gantt_overlap_count",
        help="Count of active work orders overlapping this window on the same work center.",
    )

    @api.depends("workcenter_id", "date_start", "date_finished", "state")
    def _compute_gantt_overlap_count(self):
        for order in self:
            if (
                not order.workcenter_id
                or not order.date_start
                or not order.date_finished
                or order.state in ("done", "cancel")
            ):
                order.gantt_overlap_count = 0
                continue
            domain = [
                ("id", "!=", order.id),
                ("workcenter_id", "=", order.workcenter_id.id),
                ("state", "not in", ("done", "cancel")),
                ("date_start", "<", order.date_finished),
                ("date_finished", ">", order.date_start),
            ]
            order.gantt_overlap_count = self.search_count(domain)

    def action_align_after_predecessors(self):
        """Place each selected work order directly after its latest blocking predecessor."""
        for order in self:
            predecessors = order.blocked_by_workorder_ids.filtered(
                lambda wo: wo.date_finished and wo.state != "cancel"
            )
            if not predecessors:
                continue
            anchor = max(predecessors.mapped("date_finished"))
            if order.date_start and order.date_finished and order.date_finished > order.date_start:
                span = order.date_finished - order.date_start
            else:
                minutes = order.duration_expected or 60.0
                span = timedelta(minutes=minutes)
            order.write({"date_start": anchor, "date_finished": anchor + span})
        return True

    def action_shift_window(self, delta_hours=None):
        """Shift scheduled work order windows and push overlapping downstream successors."""
        hours = (
            float(delta_hours)
            if delta_hours is not None
            else float(self.env.context.get("shift_hours", 1.0))
        )
        delta = timedelta(hours=hours)
        for order in self:
            if not order.date_start or not order.date_finished:
                continue
            new_start = order.date_start + delta
            new_end = order.date_finished + delta
            order.write({"date_start": new_start, "date_finished": new_end})
            if hours > 0:
                downstream = order.needed_by_workorder_ids.filtered(
                    lambda wo, bound=new_end: wo.date_start
                    and wo.date_finished
                    and wo.state not in ("done", "cancel")
                    and wo.date_start < bound
                )
                if downstream:
                    downstream.action_align_after_predecessors()
        return True
