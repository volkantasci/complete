# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MrpWorkcenter(models.Model):
    _inherit = "mrp.workcenter"

    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        relation="mrp_workcenter_allowed_employee_rel",
        column1="workcenter_id",
        column2="employee_id",
        string="Allowed Employees",
        domain="[('company_id', 'in', [company_id, False])]",
        help=(
            "Restrict Shop Floor execution at this work center to selected operators. "
            "Leave empty to allow everyone."
        ),
    )
    employee_costs_hour = fields.Monetary(
        string="Employee Hourly Cost",
        currency_field="currency_id",
        default=0.0,
        help=(
            "Default hourly labor cost per operator when an employee has "
            "no individual hourly cost configured."
        ),
    )

    @api.depends("time_ids", "time_ids.date_end", "time_ids.loss_type")
    def _compute_working_state(self):
        open_logs = self.env["mrp.workcenter.productivity"].search(
            [
                ("workcenter_id", "in", self.ids),
                ("date_end", "=", False),
            ]
        )
        states_by_wc = {}
        for log in open_logs:
            wc_id = log.workcenter_id.id
            if log.loss_type not in ("productive", "performance"):
                states_by_wc[wc_id] = "blocked"
            elif states_by_wc.get(wc_id) != "blocked":
                states_by_wc[wc_id] = "done"

        for wc in self:
            wc.working_state = states_by_wc.get(wc._origin.id or wc.id, "normal")

    def action_work_order(self):
        self.ensure_one()
        if self.env.user.has_group(
            "mrp_workorder.group_mrp_wo_shop_floor"
        ) and not self.env.context.get("desktop_list_view"):
            action = self.env["ir.actions.actions"]._for_xml_id("mrp_workorder.action_mrp_display")
            params = dict(action.get("params") or {})
            params["workcenter_id"] = self.id
            action["params"] = params
            ctx = (
                dict(action.get("context") or {}) if isinstance(action.get("context"), dict) else {}
            )
            ctx["workcenter_id"] = self.id
            action["context"] = ctx
            return action
        return super().action_work_order()

    @api.model
    def get_employee_barcode(self, barcode):
        if not barcode:
            return False
        emp = (
            self.env["hr.employee"]
            .sudo()
            .search(
                [
                    ("barcode", "=", barcode),
                    ("company_id", "in", self.env.companies.ids + [False]),
                ],
                limit=1,
            )
        )
        return emp.id if emp else False

    @api.model
    def action_enable_routings(self):
        cfg = self.env["res.config.settings"].sudo().create({"group_mrp_routings": True})
        cfg.execute()
        return True


class MrpWorkcenterProductivity(models.Model):
    _inherit = "mrp.workcenter.productivity"

    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Employee",
        compute="_compute_employee_id",
        store=True,
        readonly=False,
        index=True,
    )
    currency_id = fields.Many2one(
        related="workcenter_id.currency_id",
        readonly=True,
    )
    employee_cost = fields.Monetary(
        string="Employee Hourly Cost",
        currency_field="currency_id",
        compute="_compute_employee_cost",
        store=True,
        readonly=False,
    )
    total_cost = fields.Float(
        string="Total Labor Cost",
        compute="_compute_total_cost",
    )

    @api.depends("user_id")
    def _compute_employee_id(self):
        for line in self:
            if not line.employee_id and line.user_id:
                line.employee_id = line.user_id.employee_id

    @api.depends("employee_id", "employee_id.hourly_cost", "workcenter_id.employee_costs_hour")
    def _compute_employee_cost(self):
        for line in self:
            if line.workorder_id and line.workorder_id.state == "done" and line.employee_cost:
                continue
            emp_rate = (
                float(line.employee_id.sudo().hourly_cost or 0.0) if line.employee_id else 0.0
            )
            wc_rate = (
                float(line.workcenter_id.employee_costs_hour or 0.0) if line.workcenter_id else 0.0
            )
            line.employee_cost = emp_rate or wc_rate

    @api.depends("employee_cost", "duration")
    def _compute_total_cost(self):
        for line in self:
            line.total_cost = (line.employee_cost or 0.0) * (line.duration or 0.0) / 60.0
