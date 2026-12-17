# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class MrpWorkorder(models.Model):
    _inherit = "mrp.workorder"

    employee_analytic_account_line_ids = fields.Many2many(
        "account.analytic.line",
        relation="mrp_workorder_employee_analytic_rel",
        copy=False,
    )

    def _compute_duration(self):
        res = super()._compute_duration()
        self._create_or_update_analytic_entry()
        return res

    def _create_or_update_analytic_entry(self):
        res = super()._create_or_update_analytic_entry()
        self._create_or_update_employee_analytic_entry()
        return res

    def _create_or_update_employee_analytic_entry(self):
        AnalyticAccount = self.env["account.analytic.account"]
        AnalyticLine = self.env["account.analytic.line"]
        for workorder in self.sudo():
            if not workorder.id:
                continue
            workcenter = workorder.workcenter_id
            existing_lines = workorder.employee_analytic_account_line_ids
            grouped = {}
            for timer in workorder.time_ids.filtered("employee_id"):
                hours = (timer.duration or 0.0) / 60.0
                if hours <= 0.0:
                    continue
                employee = timer.employee_id
                rate = float(
                    timer.employee_cost
                    or employee.sudo().hourly_cost
                    or workcenter.employee_costs_hour
                    or 0.0
                )
                entry = grouped.setdefault(
                    employee.id,
                    {"employee": employee, "hours": 0.0, "amount": 0.0, "timer": timer},
                )
                entry["hours"] += hours
                entry["amount"] += -hours * rate
            processed_employee_ids = set()
            new_line_vals = []
            for employee_id, entry in grouped.items():
                processed_employee_ids.add(employee_id)
                employee_lines = existing_lines.filtered(
                    lambda line, emp_id=employee_id: line.employee_id.id == emp_id
                )
                if workcenter.analytic_distribution or employee_lines:
                    new_line_vals.extend(AnalyticAccount._perform_analytic_distribution(
                        workcenter.analytic_distribution,
                        entry["amount"],
                        entry["hours"],
                        employee_lines,
                        entry["timer"],
                    ))
            stale_lines = existing_lines.filtered(
                lambda line, keep=processed_employee_ids: line.employee_id.id not in keep
            )
            if stale_lines:
                stale_lines.unlink()
            if new_line_vals:
                workorder.employee_analytic_account_line_ids += AnalyticLine.sudo().create(
                    new_line_vals
                )

    def action_cancel(self):
        sudo_self = self.sudo()
        sudo_self.employee_analytic_account_line_ids.unlink()
        return super().action_cancel()
