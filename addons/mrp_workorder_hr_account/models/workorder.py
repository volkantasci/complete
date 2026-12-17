# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class LaborWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    employee_analytic_account_line_ids = (
        fields.Many2many(
            'account.analytic.line',
            relation='mrp_workorder_employee_analytic_rel',
            copy=False,
        )
    )

    def _compute_duration(self):
        result = super()._compute_duration()
        self._create_or_update_analytic_entry()  # refresh entries
        return result

    def _create_or_update_analytic_entry(self):  # base hook
        result = super()._create_or_update_analytic_entry()
        self._create_or_update_employee_analytic_entry()  # add labor
        return result

    def _employee_timer_rate(self, timer, employee, center):
        candidates = (
            timer.employee_cost,
            employee.sudo().hourly_cost,
            center.employee_costs_hour,
        )
        for candidate in candidates:
            if candidate:
                return float(candidate)
        return 0.0

    def _collect_employee_labor(self, center):
        grouped = {}
        timers = self.time_ids.filtered('employee_id')
        for timer in timers:
            minutes = timer.duration or 0.0
            hours = minutes / 60.0
            if hours <= 0.0:
                continue
            employee = timer.employee_id
            rate = self._employee_timer_rate(
                timer, employee, center
            )
            bucket = grouped.setdefault(
                employee.id,
                {
                    'employee': employee,
                    'hours': 0.0,
                    'amount': 0.0,
                    'timer': timer,
                },
            )
            bucket['hours'] += hours
            bucket['amount'] += -hours * rate
        return grouped

    def _create_or_update_employee_analytic_entry(self):  # employee
        analytic_account = self.env['account.analytic.account']
        analytic_line = self.env['account.analytic.line']
        for workorder in self.sudo():
            if not workorder.id:
                continue
            center = workorder.workcenter_id
            existing_lines = (
                workorder.employee_analytic_account_line_ids
            )
            grouped = workorder._collect_employee_labor(center)
            handled_employee_ids = set()
            new_line_vals = []
            for emp_key, entry in grouped.items():
                handled_employee_ids.add(emp_key)
                employee_lines = (
                    existing_lines.filtered(
                        lambda line, emp=emp_key: (
                            line.employee_id.id == emp
                        )
                    )
                )
                distribution = center.analytic_distribution
                if distribution or employee_lines:
                    distributed = (
                        analytic_account._perform_analytic_distribution(
                            distribution,
                            entry['amount'],
                            entry['hours'],
                            employee_lines,
                            entry['timer'],
                        )
                    )
                    new_line_vals.extend(distributed)
            obsolete_lines = existing_lines.filtered(
                lambda line, keep=handled_employee_ids: (
                    line.employee_id.id not in keep
                )
            )  # drop stale per-employee entries
            if obsolete_lines:
                obsolete_lines.unlink()
            if new_line_vals:
                created = analytic_line.sudo().create(new_line_vals)
                workorder.employee_analytic_account_line_ids += created

    def action_cancel(self):
        elevated = self.sudo()
        elevated.employee_analytic_account_line_ids.unlink()
        parent = super()
        return parent.action_cancel()