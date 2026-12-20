# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestEsgHrFleet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({"name": "ESG HR Fleet Isolated Company"})
        cls.company.write({"weekly_days_at_office": 3.5})
        cls.employee = cls._make_employee(cls.env, cls.company, "Clara Lindholm", 20)
        cls.brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Nordic Motors"})
        cls.model = cls.env["fleet.vehicle.model"].create(
            {"brand_id": cls.brand.id, "name": "E-Range"}
        )
        cls.vehicle = cls.env["fleet.vehicle"].with_company(cls.company).create(
            {
                "model_id": cls.model.id,
                "company_id": cls.company.id,
                "plan_to_change_vehicle": False,
            }
        )
        cls.vehicle.write({"co2": 120.0})
        cls.log = cls.env["fleet.vehicle.assignation.log"].create(
            {
                "vehicle_id": cls.vehicle.id,
                "driver_id": cls.employee.work_contact_id.id,
                "date_start": date(2026, 1, 16),
                "date_end": date(2026, 2, 15),
            }
        )

    @classmethod
    def _make_employee(cls, env, company, name, distance):
        employee = (
            env["hr.employee"]
            .with_company(company)
            .create(
                {
                    "name": name,
                    "company_id": company.id,
                    "distance_home_work": distance,
                }
            )
        )
        if not employee.work_contact_id:
            partner = env["res.partner"].create({"name": name, "company_id": company.id})
            employee.write({"work_contact_id": partner.id})
        return employee

    def _make_log(self, company, employee, start, end, co2=120.0):
        brand = self.env["fleet.vehicle.model.brand"].create({"name": "Brand " + employee.name})
        model = self.env["fleet.vehicle.model"].create(
            {"brand_id": brand.id, "name": "Model " + employee.name}
        )
        vehicle = self.env["fleet.vehicle"].with_company(company).create(
            {
                "model_id": model.id,
                "company_id": company.id,
                "plan_to_change_vehicle": False,
            }
        )
        vehicle.write({"co2": co2})
        return self.env["fleet.vehicle.assignation.log"].create(
            {
                "vehicle_id": vehicle.id,
                "driver_id": employee.work_contact_id.id,
                "date_start": start,
                "date_end": end,
            }
        )

    def test_01_commuting_report_monthly_proration(self):
        self.env.flush_all()
        self.assertEqual(self.log.company_id, self.company)
        rows = self.env["esg.employee.commuting.report"].sudo().search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(len(rows), 2)
        january = rows.filtered(lambda row: row.date_from == date(2026, 1, 1))
        february = rows.filtered(lambda row: row.date_from == date(2026, 2, 1))
        self.assertEqual(january.date_to, date(2026, 1, 31))
        self.assertEqual(february.date_to, date(2026, 2, 28))
        self.assertAlmostEqual(january.total_distance, 320.0, places=2)
        self.assertAlmostEqual(february.total_distance, 300.0, places=2)
        self.assertAlmostEqual(january.total_co2, 0.0384, places=6)
        self.assertAlmostEqual(february.total_co2, 0.036, places=6)
        self.assertAlmostEqual(january.co2, 120.0, places=2)

    def test_02_fleet_emission_quantity_conflicts_and_protection(self):
        factor = self.env.ref("esg_hr_fleet.employee_commuting_factor")
        self.assertEqual(factor.esg_emissions_value, 1.0)
        self.assertEqual(factor.esg_uncertainty_value, 0.2)
        self.assertEqual(factor.source_id, self.env.ref("esg.esg_emission_source_direct_1"))
        with self.assertRaises(ValidationError):
            factor.unlink()

        with self.assertRaises(ValidationError):
            self.env["esg.other.emission"].create(
                {
                    "esg_emission_factor_id": factor.id,
                    "date": date(2026, 1, 16),
                    "company_id": self.company.id,
                }
            )
        with self.assertRaises(ValidationError):
            self.env["esg.other.emission"].create(
                {
                    "esg_emission_factor_id": factor.id,
                    "date": date(2026, 1, 16),
                    "date_end": date(2026, 2, 15),
                }
            )
        with self.assertRaises(ValidationError):
            self.env["esg.other.emission"].create(
                {
                    "esg_emission_factor_id": factor.id,
                    "date_end": date(2026, 2, 15),
                    "company_id": self.company.id,
                }
            )

        emission_1 = self.env["esg.other.emission"].create(
            {
                "esg_emission_factor_id": factor.id,
                "date": date(2026, 1, 16),
                "date_end": date(2026, 2, 15),
                "company_id": self.company.id,
            }
        )
        self.assertTrue(emission_1.has_fleet_factor)
        self.assertEqual(emission_1.name, factor.name)
        self.assertTrue(emission_1.note)
        self.assertAlmostEqual(emission_1._get_commuting_quantity(), 74.4, places=2)
        self.assertEqual(emission_1.quantity, 74)
        self.assertAlmostEqual(emission_1.esg_emissions_value, 74.0, places=2)

        emission_2 = self.env["esg.other.emission"].create(
            {
                "esg_emission_factor_id": factor.id,
                "date": date(2026, 1, 20),
                "date_end": date(2026, 2, 10),
                "company_id": self.company.id,
            }
        )
        emission_3 = self.env["esg.other.emission"].create(
            {
                "esg_emission_factor_id": factor.id,
                "date": date(2026, 3, 1),
                "date_end": date(2026, 3, 31),
                "company_id": self.company.id,
            }
        )
        other_company = self.env["res.company"].create({"name": "Fleet Other Company"})
        emission_4 = self.env["esg.other.emission"].create(
            {
                "esg_emission_factor_id": factor.id,
                "date": date(2026, 1, 16),
                "date_end": date(2026, 2, 15),
                "company_id": other_company.id,
            }
        )
        self.assertEqual(emission_1.conflicting_emission_ids, emission_2)
        self.assertEqual(emission_2.conflicting_emission_ids, emission_1)
        self.assertFalse(emission_3.conflicting_emission_ids)
        self.assertFalse(emission_4.conflicting_emission_ids)
        action = emission_1.action_show_conflicting_emissions()
        self.assertEqual(action["res_model"], "esg.other.emission")
        self.assertIn(("id", "in", [emission_2.id]), action["domain"])
        self.assertEqual(
            set(
                self.env["esg.other.emission"]
                .search(
                    [
                        ("has_fleet_factor", "=", True),
                        ("company_id", "in", [self.company.id, other_company.id]),
                    ]
                )
                .ids
            ),
            {emission_1.id, emission_2.id, emission_3.id, emission_4.id},
        )

        self.env.flush_all()
        register_row = self.env["esg.carbon.emission.report"].sudo().search(
            [("id", "=", emission_1.id)]
        )
        self.assertTrue(register_row)
        self.assertTrue(register_row.has_fleet_factor)
        self.assertIn(emission_2, register_row.conflicting_emission_ids)
        self.assertAlmostEqual(register_row._get_commuting_quantity(), 74.4, places=2)

        emission_1.write({"date": date(2026, 1, 1), "date_end": date(2026, 1, 31)})
        self.assertEqual(emission_1.quantity, 38)
        self.env.flush_all()
        register_after = self.env["esg.carbon.emission.report"].sudo().search(
            [("id", "=", emission_1.id)]
        )
        self.assertAlmostEqual(
            register_after._get_commuting_quantity(), 38.4, places=2
        )

    def test_03_settings_constraint_menus_and_multi_company(self):
        self.assertEqual(
            self.env.ref("esg_hr_fleet.action_employee_commuting_report_views").view_mode,
            "pivot",
        )
        self.assertTrue(self.env.ref("esg_hr_fleet.menu_esg_employee_commuting"))
        settings_view = self.env.ref("esg_hr_fleet.res_config_settings_view_form")
        self.assertIn("weekly_days_at_office", settings_view.arch)
        self.assertIn("Employee Commuting Emission", settings_view.arch)

        settings = self.env["res.config.settings"].create(
            {"weekly_days_at_office": 4.0, "company_id": self.company.id}
        )
        settings.execute()
        self.assertAlmostEqual(self.company.weekly_days_at_office, 4.0)

        with (
            self.assertRaises(IntegrityError),
            self.env.cr.savepoint(),
            mute_logger("odoo.sql_db"),
        ):
            self.company.write({"weekly_days_at_office": 8.0})
            self.env.flush_all()

        second_company = self.env["res.company"].create({"name": "Fleet Second Company"})
        second_employee = self._make_employee(
            self.env, second_company, "Liam Patel", 18
        )
        self._make_log(
            second_company,
            second_employee,
            date(2026, 1, 1),
            date(2026, 1, 31),
            co2=90.0,
        )
        self.env.flush_all()
        fleet_user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "fleet_reader",
                    "login": "fleet_reader",
                    "email": "fleet_reader@example.com",
                    "company_id": second_company.id,
                    "company_ids": [Command.set([second_company.id])],
                    "group_ids": [
                        Command.set(
                            [
                                self.env.ref("base.group_user").id,
                                self.env.ref("fleet.fleet_group_user").id,
                            ]
                        )
                    ],
                }
            )
        )
        rows = self.env["esg.employee.commuting.report"].with_user(fleet_user).search([])
        self.assertTrue(rows)
        self.assertTrue(all(row.company_id == second_company for row in rows))
