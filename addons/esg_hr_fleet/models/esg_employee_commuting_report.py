# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class EsgEmployeeCommutingReport(models.Model,):
    _name = "esg.employee.commuting.report"
    _description = "Employee Commuting Report"
    _auto = False
    _order = "date_from desc, id desc"

    driver_id = fields.Many2one("res.partner", string="Driver", readonly=True)
    vehicle_id = fields.Many2one("fleet.vehicle", string="Vehicle", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    date_from = fields.Date(string="From", readonly=True)
    date_to = fields.Date(string="To", readonly=True)
    co2 = fields.Float(string="CO2 (g/km)", readonly=True)
    total_distance = fields.Float(string="Distance (km)", readonly=True)
    total_co2 = fields.Float(string="CO2 (t)", readonly=True)

    def init(self):
        self.env.registry.post_init(self._create_commuting_report_view, self.env.cr)

    def _create_commuting_report_view(self, cr):
        cr.execute(
            """
            CREATE OR REPLACE VIEW esg_employee_commuting_report AS
            SELECT
                ROW_NUMBER() OVER (ORDER BY l.id, months.month_start)::integer AS id,
                l.driver_id AS driver_id,
                l.vehicle_id AS vehicle_id,
                fv.company_id AS company_id,
                months.month_start::date AS date_from,
                (months.month_start + INTERVAL '1 month' - INTERVAL '1 day')::date AS date_to,
                COALESCE(fv.co2, 0.0)::double precision AS co2,
                (
                    (
                        LEAST(
                            COALESCE(l.date_end, CURRENT_DATE),
                            (months.month_start + INTERVAL '1 month'
                                - INTERVAL '1 day')::date
                        )
                        - GREATEST(
                            COALESCE(l.date_start, CURRENT_DATE),
                            months.month_start::date
                        )
                        + 1
                    )
                    * COALESCE(emp.commute_km, 0.0)
                    * 2.0
                    * (COALESCE(company.weekly_days_at_office, 0.0) / 7.0)
                )::double precision AS total_distance,
                (
                    (
                        LEAST(
                            COALESCE(l.date_end, CURRENT_DATE),
                            (months.month_start + INTERVAL '1 month'
                                - INTERVAL '1 day')::date
                        )
                        - GREATEST(
                            COALESCE(l.date_start, CURRENT_DATE),
                            months.month_start::date
                        )
                        + 1
                    )
                    * COALESCE(emp.commute_km, 0.0)
                    * 2.0
                    * (COALESCE(company.weekly_days_at_office, 0.0) / 7.0)
                    * COALESCE(fv.co2, 0.0)
                    / 1000000.0
                )::double precision AS total_co2
            FROM fleet_vehicle_assignation_log l
            JOIN fleet_vehicle fv ON fv.id = l.vehicle_id
            JOIN res_company company ON company.id = fv.company_id
            CROSS JOIN LATERAL generate_series(
                date_trunc('month', COALESCE(l.date_start, CURRENT_DATE))::timestamp,
                date_trunc('month', COALESCE(l.date_end, CURRENT_DATE))::timestamp,
                INTERVAL '1 month'
            ) AS months(month_start)
            LEFT JOIN LATERAL (
                SELECT
                    CASE WHEN hv.distance_home_work_unit = 'miles'
                        THEN hv.distance_home_work * 1.609
                        ELSE hv.distance_home_work END AS commute_km
                FROM hr_employee emp
                JOIN hr_version hv ON hv.id = emp.current_version_id
                WHERE emp.work_contact_id = l.driver_id
                ORDER BY emp.active DESC, emp.id
                LIMIT 1
            ) emp ON TRUE
            WHERE LEAST(
                    COALESCE(l.date_end, CURRENT_DATE),
                    (months.month_start + INTERVAL '1 month' - INTERVAL '1 day')::date
                )
                >= GREATEST(COALESCE(l.date_start, CURRENT_DATE), months.month_start::date)
            """
        )
