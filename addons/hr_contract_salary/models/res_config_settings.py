# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    access_token_validity = fields.Integer(
        string="Candidate Offer Link Validity (Days)",
        default=30,
        config_parameter="hr_contract_salary.access_token_validity",
    )
    employee_salary_simulator_link_validity = fields.Integer(
        string="Employee Salary Simulator Link Validity (Days)",
        default=30,
        config_parameter="hr_contract_salary.employee_salary_simulator_link_validity",
    )

    @api.constrains("access_token_validity", "employee_salary_simulator_link_validity")
    def _check_positive_link_validity(self):
        for settings in self:
            if settings.access_token_validity is not None and settings.access_token_validity <= 0:
                raise ValidationError(
                    self.env._("Candidate offer link validity must be greater than zero.")
                )
            if (
                settings.employee_salary_simulator_link_validity is not None
                and settings.employee_salary_simulator_link_validity <= 0
            ):
                raise ValidationError(
                    self.env._(
                        "Employee salary simulator link validity must be greater than zero."
                    )
                )
