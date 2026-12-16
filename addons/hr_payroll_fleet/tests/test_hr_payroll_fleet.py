# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class FleetPayrollCase(TransactionCase):
    def test_vehicle_model_salary_fields(self):
        brand = self.env["fleet.vehicle.model.brand"].create(
            {"name": "Payroll Fleet Brand"}
        )
        model = self.env["fleet.vehicle.model"].create(
            {"name": "Payroll Fleet Model", "brand_id": brand.id}
        )
        self.assertFalse(model.can_be_requested)
        self.assertEqual(model.default_car_value, 0.0)
        model.write(
            {"can_be_requested": True, "default_car_value": 46500.0}
        )
        self.assertTrue(model.can_be_requested)
        self.assertEqual(model.default_car_value, 46500.0)

    def test_drivers_without_running_contract_warning_seeded(self):
        warning = self.env.ref(
            "hr_payroll_fleet.hr_payroll_warning_vehicle_without_running_contract",
            raise_if_not_found=False,
        )
        self.assertTrue(warning)
        self.assertEqual(
            warning.name, "Drivers Without Running Contract"
        )
        self.assertEqual(warning.warning_type, "domain")
        self.assertTrue(warning.display_on_dashboard)
