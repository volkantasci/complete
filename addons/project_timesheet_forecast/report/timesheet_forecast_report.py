# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models, tools


class ProjectTimesheetForecastAnalysis(models.Model):
    _name = "project.timesheet.forecast.report.analysis"
    _description = (
        "Planning & Timesheets "
        "Analysis"
    )
    _auto = False
    _order = "entry_date desc"
    _rec_name = "entry_date"

    entry_date = fields.Date(string="Date")
    employee_id = fields.Many2one(comodel_name="hr.employee", string="Employee")
    company_id = fields.Many2one(comodel_name="res.company", string="Company")
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="company_id.currency_id",
    )
    project_id = fields.Many2one(comodel_name="project.project", string="Project")
    task_id = fields.Many2one(comodel_name="project.task", string="Task")
    line_type = fields.Selection(
        [("forecast", "Planning"), ("timesheet", "Timesheet")],
        string="Line Type",
    )
    effective_hours = fields.Float(string="Actual Time")
    planned_hours = fields.Float(string="Planned Time")
    difference = fields.Float(string="Time Variance(Planned - Actual)")
    is_published = fields.Boolean(string="Is Published")
    effective_costs = fields.Monetary(
        string="Actual Costs", currency_field="currency_id"
    )
    planned_costs = fields.Monetary(
        string="Planned Costs", currency_field="currency_id"
    )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        sql_view = (
            f"CREATE OR REPLACE VIEW {self._table} AS ("
            f"{self._select()}"
            f"{self._from()}"
            f"{self._where()}"
            f"{self._select_union()}"
            f"{self._from_union()}"
            f"{self._from_union_timesheet_uom()}"
            f"{self._where_union()}"
            ")"
        )
        self.env.cr.execute(sql_view)

    def _flush_report_sources(self):
        for model_name in (
            "planning.slot",
            "account.analytic.line",
            "hr.employee",
            "resource.resource",
            "resource.calendar",
            "resource.calendar.attendance",
            "resource.calendar.leaves",
        ):
            if model_name in self.env:
                self.env[model_name].flush_model()
        # Surrogate ROW_NUMBER() ids can shift whenever underlying slots,
        # timesheets, calendars, or leaves change in the same transaction.
        self.invalidate_model()

    @api.model
    def _search(self, *args, **kwargs) -> object:
        self._flush_report_sources()
        return super()._search(*args, **kwargs)

    @api.model
    def _read_group(self, *args, **kwargs):
        self._flush_report_sources()
        return super()._read_group(*args, **kwargs)

    @api.model
    def formatted_read_group(
        self, domain, groupby=(), aggregates=(), having=(), offset=0, limit=None, order=None
    ):
        self._flush_report_sources()
        # Pivot & graph readings rank date groups newest-first by default so
        # the monthly comparison opens on the most recent period (S9/A26).
        if not order and groupby:
            order = ", ".join(
                f"{spec} DESC" if spec.startswith("entry_date") else spec
                for spec in groupby
            )
        return super().formatted_read_group(
            domain,
            groupby,
            aggregates,
            having=having,
            offset=offset,
            limit=limit,
            order=order,
        )

    # ------------------------------------------------------------------
    # SQL view composition (R18): planning branch UNION timesheet branch
    # ------------------------------------------------------------------
    def _select(self) -> str:
        # Planning branch: every dated shift is expanded across its daily
        # series; ``allocated_hours`` prorates over the shift's working-day
        # count (GREATEST(count, 1)). Surrogate positive ids keep the rows
        # unique for drill-downs while the timesheet branch stays negative.
        # Day buckets use the stored naive UTC wall-clock dates.
        return (
            " SELECT ROW_NUMBER() OVER () AS id,"
            "   Y.entry_date AS entry_date,"
            "   Y.employee_id AS employee_id,"
            "   Y.company_id AS company_id,"
            "   Y.project_id AS project_id,"
            "   Y.task_id AS task_id,"
            "   'forecast' AS line_type,"
            "   Y.effective_hours AS effective_hours,"
            "   Y.planned_hours AS planned_hours,"
            "   Y.difference AS difference,"
            "   Y.is_published AS is_published,"
            "   Y.effective_costs AS effective_costs,"
            "   Y.planned_costs AS planned_costs"
            " FROM ("
            "   SELECT"
            "     W.entry_date AS entry_date,"
            "     W.employee_id AS employee_id,"
            "     W.company_id AS company_id,"
            "     W.project_id AS project_id,"
            "     W.task_id AS task_id,"
            "     0::double precision AS effective_hours,"
            "     (W.allocated_hours / GREATEST(W.working_days, 1))"
            "       ::double precision AS planned_hours,"
            "     (W.allocated_hours / GREATEST(W.working_days, 1))"
            "       ::double precision AS difference,"
            "     (W.state = '2_published') AS is_published,"
            "     0::double precision AS effective_costs,"
            "     (W.allocated_hours / GREATEST(W.working_days, 1)"
            "       * COALESCE(W.hourly_cost, 0))::double precision AS planned_costs"
            "   FROM ("
        )

    def _from(self) -> str:
        # Human resources only: shifts reach employees through Complete's
        # ``resource_ids`` many2many relation table and ``hr_employee``'s
        # ``resource_id`` back link.
        return (
            "     SELECT"
            "       F.company_id AS company_id,"
            "       F.project_id AS project_id,"
            "       F.task_id AS task_id,"
            "       F.allocated_hours AS allocated_hours,"
            "       F.state AS state,"
            "       E.id AS employee_id,"
            "       E.hourly_cost AS hourly_cost,"
            "       D.day::date AS entry_date,"
            "       COUNT(*) OVER (PARTITION BY F.id, RR.id) AS working_days"
            "     FROM planning_slot F"
            "     JOIN planning_slot_resource_resource_rel REL"
            "       ON REL.planning_slot_id = F.id"
            "     JOIN resource_resource RR ON RR.id = REL.resource_resource_id"
            "       AND RR.resource_type = 'user'"
            "     JOIN hr_employee E ON E.resource_id = RR.id"
            "     CROSS JOIN LATERAL generate_series("
            "       F.start_datetime::date, F.end_datetime::date, '1 day'::interval"
            "     ) AS D(day)"
        )

    def _where(self) -> str:
        # A day counts towards the proration when the resource's calendar
        # defines any attendance for that weekday (or the resource carries no
        # calendar at all) and no absence leave bound to the resource or the
        # company covers it. Duration-based and hour-bounded attendances both
        # mark their weekday as working.
        return (
            "     WHERE F.start_datetime IS NOT NULL"
            "       AND F.end_datetime IS NOT NULL"
            "       AND (RR.calendar_id IS NULL OR EXISTS ("
            "         SELECT 1 FROM resource_calendar_attendance A"
            "         WHERE A.calendar_id = RR.calendar_id"
            "           AND ((A.date IS NULL"
            "             AND A.dayofweek ="
            "             ((EXTRACT(ISODOW FROM D.day)::integer - 1)::text)"
            "             OR A.date = D.day::date)"
            "       ))"
            "       AND NOT EXISTS ("
            "         SELECT 1 FROM resource_calendar_leaves L"
            "         WHERE (L.resource_id = RR.id OR L.resource_id IS NULL)"
            "           AND (L.company_id = F.company_id OR L.company_id IS NULL)"
            "           AND L.date_from::date <= D.day::date"
            "           AND L.date_to::date >= D.day::date)"
            "       )"
            "     ) W"
            "   ) Y"
        )

    def _select_union(self) -> str:
        # Timesheet branch: logged lines up to today normalized to hours via
        # the UoM factor (the Working Time category reference unit is the
        # hour), contributing negative variance so graphs plot actual time
        # beside the positive planning allocation. Negative ids keep both
        # branches disjoint.
        return (
            " UNION ALL "
            " SELECT"
            "   -A.id AS id,"
            "   A.date AS entry_date,"
            "   A.employee_id AS employee_id,"
            "   A.company_id AS company_id,"
            "   A.project_id AS project_id,"
            "   A.task_id AS task_id,"
            "   'timesheet' AS line_type,"
            "   (A.unit_amount * COALESCE(U.factor, 1))::double precision"
            "     AS effective_hours,"
            "   0::double precision AS planned_hours,"
            "   -(A.unit_amount * COALESCE(U.factor, 1))::double precision"
            "     AS difference,"
            "   TRUE AS is_published,"
            "   (A.unit_amount * COALESCE(U.factor, 1)"
            "     * COALESCE(EC.hourly_cost, 0))::double precision AS effective_costs,"
            "   0::double precision AS planned_costs"
        )

    def _from_union(self) -> str:
        return (
            "  FROM account_analytic_line A"
            "  LEFT JOIN hr_employee EC ON EC.id = A.employee_id"
        )

    def _from_union_timesheet_uom(self) -> str:
        return "  LEFT JOIN uom_uom U ON U.id = A.product_uom_id"

    def _where_union(self) -> str:
        return "  WHERE A.project_id IS NOT NULL AND A.date <= CURRENT_DATE"