# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import fields, models

# Junction repair for a latent defect in the sibling ``project_forecast``
# extension of this report: its ``_select()`` suffix is appended without a
# leading separator ("... s.state AS state" + " s.project_id AS project_id"),
# which yields invalid SQL whenever ``registry.init_models()`` recreates the
# view (module install/upgrade always re-inits extended models). Normalising
# the known broken junction keeps co-installation installable; the substitute
# degrades to a no-op as soon as the sibling emits its own comma.
_BROKEN_STATE_PROJECT_JUNCTION = re.compile(r"\bAS state\s+s\.project_id\b")


class ProjectTimesheetForecastPlanningAnalysis(models.Model):
    _inherit = (
        "planning.analysis.report"
    )

    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="company_id.currency_id",
    )
    effective_hours = fields.Float(string="Effective Time", readonly=True)
    percentage_hours = fields.Float(
        string="Progress %",
        readonly=True,
        aggregator="avg",
    )
    remaining_hours = fields.Float(
        string="Time Remaining",
        readonly=True,
        groups="hr_timesheet.group_hr_timesheet_approver",
    )
    allocated_hours_cost = fields.Monetary(
        string="Allocated Time Cost",
        readonly=True,
        currency_field="currency_id",
        groups="hr.group_hr_user",
    )
    effective_hours_cost = fields.Monetary(
        string="Effective Time Cost",
        readonly=True,
        currency_field="currency_id",
        groups="hr.group_hr_user",
    )

    def _select(self) -> str:
        # Effective time mirrors ``planning.slot._get_timesheet_domain()``;
        # costs value the shift's average human-resource hourly cost against
        # the allocated and recorded hours respectively.
        upstream = _BROKEN_STATE_PROJECT_JUNCTION.sub(
            "AS state, s.project_id", super()._select()
        )
        return upstream + (
            " , COALESCE(TSE.effective_hours, 0) AS effective_hours,"
            " CASE WHEN s.allocated_hours > 0"
            "   THEN COALESCE(TSE.effective_hours, 0) * 100.0 / s.allocated_hours"
            "   ELSE 0 END AS percentage_hours,"
            " s.allocated_hours - COALESCE(TSE.effective_hours, 0)"
            " AS remaining_hours,"
            " s.allocated_hours * COALESCE(RSC.avg_hourly_cost, 0)"
            " AS allocated_hours_cost,"
            " COALESCE(TSE.effective_hours, 0) * COALESCE(RSC.avg_hourly_cost, 0)"
            " AS effective_hours_cost"
        )

    def _join(self) -> str:
        # Both lateral subqueries aggregate to exactly one row, so the shift
        # cardinality of the base view is preserved. The employee set walks
        # Complete's ``resource_ids`` relation table like the SQL report does.
        return super()._join() + (
            " LEFT JOIN LATERAL ("
            "   SELECT COALESCE(SUM(A.unit_amount * COALESCE(U.factor, 1)), 0)"
            "     AS effective_hours"
            "   FROM account_analytic_line A"
            "   LEFT JOIN uom_uom U ON U.id = A.product_uom_id"
            "   WHERE A.project_id = s.project_id"
            "     AND A.date >= (s.start_datetime)::date"
            "     AND A.date <= (s.end_datetime)::date"
            "     AND A.employee_id IN ("
            "       SELECT E.id"
            "       FROM planning_slot_resource_resource_rel REL"
            "       JOIN resource_resource RR"
            "         ON RR.id = REL.resource_resource_id"
            "         AND RR.resource_type = 'user'"
            "       JOIN hr_employee E ON E.resource_id = RR.id"
            "       WHERE REL.planning_slot_id = s.id)"
            "     AND ("
            "       (s.task_id IS NOT NULL AND A.task_id IN ("
            "         WITH RECURSIVE task_tree(id) AS ("
            "           SELECT s.task_id"
            "           UNION ALL"
            "           SELECT T.id FROM project_task T"
            "           JOIN task_tree TT ON T.parent_id = TT.id"
            "         )"
            "         SELECT id FROM task_tree))"
            "       OR (s.task_id IS NULL AND A.task_id IS NULL)"
            "     )"
            " ) TSE ON TRUE"
            " LEFT JOIN LATERAL ("
            "   SELECT AVG(E.hourly_cost) AS avg_hourly_cost"
            "   FROM planning_slot_resource_resource_rel REL"
            "   JOIN resource_resource RR"
            "     ON RR.id = REL.resource_resource_id"
            "     AND RR.resource_type = 'user'"
            "   JOIN hr_employee E ON E.resource_id = RR.id"
            "   WHERE REL.planning_slot_id = s.id"
            " ) RSC ON TRUE"
        )