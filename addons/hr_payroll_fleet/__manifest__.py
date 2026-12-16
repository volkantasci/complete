# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Payroll - Fleet",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Payroll",
    "summary": "Fleet vehicle catalog salary fields and drivers without running contract warning",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["hr_payroll", "hr_fleet"],
    "data": [
        "data/hr_payroll_fleet_data.xml",
        "views/fleet_vehicle_model_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
