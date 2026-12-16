# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase


class FleetPayrollInstallCase(TransactionCase):
    def test_hr_payroll_fleet_installs_by_itself(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "hr_payroll_fleet")]
        )
        self.assertEqual(module.state, "installed")
        self.assertTrue(module.auto_install)
        self.assertFalse(module.application)
        self.assertEqual(
            set(module.dependencies_id.mapped("name")),
            {"hr_payroll", "hr_fleet"},
        )
        self.assertTrue(
            self.env["fleet.vehicle.model"]._fields.get(
                "can_be_requested"
            )
        )
        self.assertTrue(
            self.env["fleet.vehicle.model"]._fields.get(
                "default_car_value"
            )
        )
