# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    is_billable = fields.Boolean(
        string="Is Billable",
        compute="_compute_is_billable",  # billable flag
        compute_sudo=True,
        compute_sql="_sql_compute_is_billable",  # sql counterpart
        inverse="_inverse_is_billable",  # billable inverse
        search="_search_is_billable",
        help="Whether this time entry is linked to a sales order item.",
    )
    is_billable_select = fields.Selection(  # groupable indicator
        selection=[("true", "Billable"), ("false", "Non-Billable")],
        string="Billable Status",
        compute="_compute_is_billable_select",
        compute_sudo=True,
        compute_sql="_sql_compute_is_billable_select",
        search="_search_is_billable_select",
        help="Searchable and groupable billability indicator.",
    )
    has_available_so = fields.Boolean(  # available so
        string="Has Available Sales Order Item",
        compute="_compute_has_available_so",
        compute_sudo=True,
        help="Whether a sales order item can still be billed for this entry.",
    )
    can_validate = fields.Boolean(
        string="Can Validate",
        compute="_compute_can_validate",
        help="Whether the current user may validate this entry.",
    )

    @api.depends("so_line")
    def _compute_is_billable(self):  # compute flag
        for line in self:
            line.is_billable = bool(line.so_line)

    @api.depends("so_line")
    def _compute_is_billable_select(self):
        for line in self:
            line.is_billable_select = "true" if line.so_line else "false"

    def _sql_compute_is_billable(self, table):  # sql expression
        return SQL("(%s IS NOT NULL)", table.so_line)

    def _sql_compute_is_billable_select(self, table):
        return SQL(
            "CASE WHEN %s IS NOT NULL THEN 'true' ELSE 'false' END",
            table.so_line,
        )

    def _search_is_billable(self, operator, value):
        if operator in ("=", "=="):
            wants_billable = bool(value)
        elif operator in ("!=", "<>"):
            wants_billable = not bool(value)
        else:
            return NotImplemented
        return Domain("so_line", "!=" if wants_billable else "=", False)

    def _search_is_billable_select(self, operator, value):
        if operator in ("=", "==", "in", "ilike", "like"):
            if operator == "in":
                wants = "true" in (value or [])
            else:
                wants = value == "true" if isinstance(value, str) else bool(value)
            return Domain("so_line", "!=" if wants else "=", False)
        if operator in ("!=", "<>", "not in", "not ilike", "not like"):
            if isinstance(value, str):
                wants = value != "true"
            elif isinstance(value, list | tuple):
                wants = "false" in value
            else:
                wants = not bool(value)
            return Domain("so_line", "!=" if wants else "=", False)
        return NotImplemented

    def _inverse_is_billable(self):  # write inverse
        for line in self:
            if not line._is_updatable_timesheet():
                continue
            line.is_so_line_edited = True
            if line.is_billable:
                if line.project_id and line.project_id.allow_billable:
                    line.so_line = line._timesheet_determine_sale_line()
                else:
                    line.so_line = False
            else:
                line.so_line = False

    @api.depends("so_line", "task_id.sale_line_id", "project_id.sale_line_id", "employee_id")
    def _compute_has_available_so(self):  # available so flag
        for line in self:
            has_so = bool(line.so_line)
            if not has_so and line.project_id and line.project_id.allow_billable:
                has_so = bool(line._timesheet_determine_sale_line())
            line.has_available_so = has_so

    @api.depends(
        "task_id.sale_line_id",
        "project_id.sale_line_id",
        "employee_id",
        "project_id.allow_billable",
    )
    @api.depends_context("uid")
    def _compute_so_line(self):
        updatable = self.filtered(lambda line: line._is_updatable_timesheet())
        if updatable:
            super(AccountAnalyticLine, updatable)._compute_so_line()
        for line in self - updatable:
            if line._origin:
                line.so_line = line._origin.so_line

    def _is_updatable_timesheet(self):
        return super()._is_updatable_timesheet() and not self.validated  # block validated

    def _get_timesheets_to_merge(self):
        """Exclude lines whose reinvoicing move is already posted (R36)."""
        return super()._get_timesheets_to_merge().filtered(
            lambda ln: not (ln.reinvoice_move_id and ln.reinvoice_move_id.state == "posted")
        )

    @api.model
    def grid_update_cell(self, domain, measure_field_name, value):  # grid guard
        invoiced = self.sudo().search(
            Domain.AND(
                [
                    Domain(domain or []),
                    Domain("reinvoice_move_id", "!=", False),
                ]
            ),
            limit=1,
        )
        if invoiced:
            raise UserError(
                self.env._(
                    "This cell contains invoiced entries and cannot be updated in the grid."
                )
            )
        return super().grid_update_cell(domain, measure_field_name, value)

    @api.model
    def _get_invoiced_timesheet_domain(self):  # invoiced entries
        return [
            ("project_id", "!=", False),
            ("reinvoice_move_id", "!=", False),
        ]

    def _timesheet_get_portal_domain(self):
        domain = super()._timesheet_get_portal_domain()
        policy = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_str("sale.invoiced_timesheet")
            or "all"
        )
        if policy == "approved":
            domain = Domain.AND([domain, Domain("validated", "=", True)])
        return domain

    def _compute_can_validate(self):
        self._compute_user_can_validate()
        for line in self:
            line.can_validate = line.user_can_validate

    def action_invalidate_timesheet(self):  # reset to draft
        invoiced = self.filtered(
            lambda line: line.reinvoice_move_id
            and line.reinvoice_move_id.state != "cancel"
        )
        if invoiced:
            raise UserError(
                self.env._("Invoiced timesheets cannot be reset to draft.")
            )
        return super().action_invalidate_timesheet()  # delegated

    @api.model
    def get_kpi_data(self, date_start, date_stop):  # wire kpi payload
        start = fields.Date.to_date(date_start)
        stop = fields.Date.to_date(date_stop)
        company = self.env.company
        user = self.env.user
        employee = user.sudo().employee_id
        if not employee:
            employee = self.env["hr.employee"].sudo().search(
                [("user_id", "=", user.id), ("company_id", "=", company.id)],
                limit=1,
            )
        domain = [
            ("project_id", "!=", False),
            ("employee_id", "=", employee.id if employee else False),
            ("date", ">=", start),
            ("date", "<=", stop),
            ("company_id", "in", self.env.companies.ids),
        ]
        lines = self.sudo().search(domain)
        hours_worked = sum(lines.mapped("unit_amount"))
        hours_billable = sum(
            lines.filtered(lambda line: line.so_line).mapped("unit_amount")
        )
        target = employee.billable_time_target if employee else 0.0
        rate = (hours_billable / target * 100.0) if target else 0.0
        return {
            "employee_id": employee.id if employee else False,
            "employee_name": employee.name if employee else "",
            "date_start": fields.Date.to_string(start),
            "date_stop": fields.Date.to_string(stop),
            "hours_worked": round(hours_worked, 2),
            "hours_billable": round(hours_billable, 2),
            "billable_target": round(target, 2),
            "billing_rate": round(rate, 2),
            "below_target": bool(target and hours_billable < target),
            "show_rates": bool(company.timesheet_show_rates),
            "show_leaderboard": bool(company.timesheet_show_leaderboard),
        }

    def action_open_account_analytic_line_origine(self):
        self.ensure_one()
        if self.so_line:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Sales Order Item"),
                "res_model": "sale.order.line",
                "res_id": self.so_line.id,
                "views": [[False, "form"]],
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Timesheet Entry"),
            "res_model": self._name,
            "res_id": self.id,
            "views": [[False, "form"]],
        }
