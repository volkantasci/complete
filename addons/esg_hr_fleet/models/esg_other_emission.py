# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EsgOtherEmission(models.Model,):
    _name = "esg.other.emission"
    _inherit = ["esg.other.emission"]

    has_fleet_factor = fields.Boolean(
        string="Employee Commuting",
        compute="_compute_has_fleet_factor",
        search="_search_has_fleet_factor",
    )
    conflicting_emission_ids = fields.Many2many(
        "esg.other.emission",
        string="Conflicting Emissions",
        compute="_compute_conflicting_emission_ids",
    )
    quantity = fields.Integer(
        string="Quantity",
        default=1,
        required=True,
        compute="_compute_quantity",
        store=True,
        readonly=False,
        precompute=True,
    )

    @api.model
    def _get_commuting_factor(self):
        return self.env.ref(
            "esg_hr_fleet.employee_commuting_factor", raise_if_not_found=False
        )

    def _is_commuting_factor(self, factor):
        commuting_factor = self._get_commuting_factor()
        return bool(commuting_factor and factor and factor == commuting_factor)

    @api.depends("esg_emission_factor_id",)
    def _compute_has_fleet_factor(self,):
        for emission in self:
            emission.has_fleet_factor = self._is_commuting_factor(
                emission.esg_emission_factor_id
            )

    @api.model
    def _search_has_fleet_factor(self, operator, value,):
        factor = self._get_commuting_factor()
        if operator in ("in", "not in"):
            try:
                values = set(value)
            except TypeError:
                values = {value}
            if True in values and False in values:
                return []
            want = (True in values) if operator == "in" else (False in values)
        else:
            want = bool(value) if operator in ("=", "==") else not bool(value)
        if not factor:
            return [] if not want else [("id", "=", 0)]
        return [("esg_emission_factor_id", "=" if want else "!=", factor.id)]

    @api.depends("esg_emission_factor_id", "date", "date_end", "company_id")
    def _compute_conflicting_emission_ids(self,):
        factor = self._get_commuting_factor()
        Other = self.env["esg.other.emission"]
        for emission in self:
            if (
                not factor
                or emission.esg_emission_factor_id != factor
                or not emission.date
                or not emission.date_end
                or not emission.company_id
            ):
                emission.conflicting_emission_ids = Other
                continue
            domain = [
                ("company_id", "=", emission.company_id.id),
                ("esg_emission_factor_id", "=", factor.id),
                ("date", "<=", emission.date_end),
                ("date_end", ">=", emission.date),
            ]
            if emission.id:
                domain.append(("id", "!=", emission.id))
            emission.conflicting_emission_ids = self.search(domain)

    @api.depends("esg_emission_factor_id", "date", "date_end", "company_id")
    def _compute_quantity(self):
        for emission in self:
            if self._is_commuting_factor(emission.esg_emission_factor_id):
                emission.quantity = int(round(emission._get_commuting_quantity()))
            else:
                emission.quantity = emission.quantity or 1

    def _get_commuting_quantity(self):
        self.ensure_one()
        if not (self.date and self.date_end and self.company_id):
            return 0.0
        self.env.flush_all()
        self.env.cr.execute(
            """
            SELECT COALESCE(SUM(
                (
                    LEAST(COALESCE(l.date_end, %(date_end)s), %(date_end)s)
                    - GREATEST(COALESCE(l.date_start, %(date)s), %(date)s)
                    + 1
                )
                * COALESCE(emp.commute_km, 0.0)
                * 2.0
                * (COALESCE(company.weekly_days_at_office, 0.0) / 7.0)
                * COALESCE(fv.co2, 0.0)
                / 1000.0
            ), 0.0)
            FROM fleet_vehicle_assignation_log l
            JOIN fleet_vehicle fv ON fv.id = l.vehicle_id
            JOIN res_company company ON company.id = fv.company_id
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
            WHERE fv.company_id = %(company_id)s
              AND COALESCE(l.date_start, %(date)s) <= %(date_end)s
              AND COALESCE(l.date_end, %(date_end)s) >= %(date)s
              AND LEAST(COALESCE(l.date_end, %(date_end)s), %(date_end)s)
                  >= GREATEST(COALESCE(l.date_start, %(date)s), %(date)s)
            """,
            {
                "date": self.date,
                "date_end": self.date_end,
                "company_id": self.company_id.id,
            },
        )
        row = self.env.cr.fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        factor = self._get_commuting_factor()
        prepared = []
        for vals in vals_list:
            vals = dict(vals)
            factor_id = vals.get("esg_emission_factor_id")
            if isinstance(factor_id, (list, tuple)):
                factor_id = factor_id[0] if factor_id else False
            is_commuting = bool(
                factor
                and factor_id
                and (factor_id == factor.id or str(factor_id) == str(factor.id))
            )
            if is_commuting:
                missing = [
                    label
                    for key, label in (
                        ("date", self.env._("Start Date")),
                        ("date_end", self.env._("End Date")),
                        ("company_id", self.env._("Company")),
                    )
                    if not vals.get(key)
                ]
                if missing:
                    raise ValidationError(
                        self.env._(
                            "Fleet commuting emissions require a Start Date, an End Date, "
                            "and a Company."
                        )
                    )
                vals.setdefault("name", factor.name)
                if not vals.get("note"):
                    vals["note"] = self.env._(
                        "Employee commuting emissions from %(start)s to %(end)s.",
                        start=vals["date"],
                        end=vals["date_end"],
                    )
                vals.pop("quantity", None)
            prepared.append(vals)
        records = super().create(prepared)
        for emission in records.filtered("has_fleet_factor"):
            emission.quantity = int(round(emission._get_commuting_quantity()))
        return records

    def action_show_conflicting_emissions(self,):
        self.ensure_one()
        conflicting_ids = self.conflicting_emission_ids.ids
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Conflicting Fleet Emissions"),
            "res_model": "esg.other.emission",
            "view_mode": "list,form",
            "domain": [("id", "in", conflicting_ids)],
            "target": "new",
        }
