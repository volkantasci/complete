# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools


class CompletePlanningAnalysis(models.Model):
    _name = "planning.analysis.report"
    _description = "Shift Allocation Analysis"
    _auto = False
    _order = "start_datetime desc, id desc"

    slot_id = fields.Many2one(comodel_name="planning.slot", string="Shift", readonly=True)
    allocated_hours = fields.Float(string="Allocated Time", readonly=True)
    allocated_percentage = fields.Float(
        string="Allocated Time %",
        readonly=True,
        aggregator="avg",
    )
    company_id = fields.Many2one(comodel_name="res.company", string="Company", readonly=True)
    department_id = fields.Many2one(
        comodel_name="hr.department", string="Department", readonly=True
    )
    employee_ids = fields.Many2many(
        string="Employees",
        related="slot_id.employee_ids",
        readonly=True,
    )
    end_datetime = fields.Datetime(string="End Date", readonly=True)
    manager_id = fields.Many2one(comodel_name="hr.employee", string="Manager", readonly=True)
    name = fields.Text(string="Note", readonly=True)
    publication_warning = fields.Boolean(string="Modified Since Publication", readonly=True)
    recurrency_id = fields.Many2one(
        comodel_name="planning.recurrency", string="Recurrence", readonly=True
    )
    resource_ids = fields.Many2many(
        comodel_name="resource.resource",
        relation="planning_slot_resource_resource_rel",
        column1="planning_slot_id",
        column2="resource_resource_id",
        string="Resources",
        readonly=True,
    )
    role_id = fields.Many2one(comodel_name="planning.role", string="Role", readonly=True)
    start_datetime = fields.Datetime(string="Start Date", readonly=True)
    state = fields.Selection(
        [("1_draft", "Draft"), ("2_published", "Scheduled")],
        string="Status",
        readonly=True,
    )
    user_ids = fields.Many2many(
        string="Users",
        related="slot_id.user_ids",
        readonly=True,
    )
    switch_employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        relation="planning_slot_switch_hr_employee_rel",
        column1="planning_slot_id",
        column2="hr_employee_id",
        string="Replacement Requesters",
        readonly=True,
    )

    def _select(self) -> str:
        return (
            " SELECT"
            " s.id AS id,"
            " s.id AS slot_id,"
            " s.allocated_hours AS allocated_hours,"
            " s.allocated_percentage AS allocated_percentage,"
            " s.company_id AS company_id,"
            " s.department_id AS department_id,"
            " s.end_datetime AS end_datetime,"
            " s.manager_id AS manager_id,"
            " s.name AS name,"
            " s.publication_warning AS publication_warning,"
            " s.recurrency_id AS recurrency_id,"
            " s.role_id AS role_id,"
            " s.start_datetime AS start_datetime,"
            " s.state AS state"
        )

    def _from(self) -> str:
        return " FROM planning_slot s"

    def _join(self) -> str:
        return ""

    def _where(self) -> str:
        return " WHERE s.start_datetime IS NOT NULL AND s.end_datetime IS NOT NULL"

    def _group_by(self) -> str:
        return ""

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        sql_view = (
            f"CREATE OR REPLACE VIEW {self._table} AS ("
            f"{self._select()}"
            f"{self._from()}"
            f"{self._join()}"
            f"{self._where()}"
            f"{self._group_by()}"
            ")"
        )
        self.env.cr.execute(sql_view)
