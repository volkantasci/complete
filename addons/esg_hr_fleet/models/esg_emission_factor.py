# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import ValidationError


class EsgEmissionFactor(models.Model,):
    _name = "esg.emission.factor"
    _inherit = ["esg.emission.factor"]

    @api.ondelete(at_uninstall=False)
    def _prevent_unlinking_commuting_factor(self,):
        commuting_factor = self.env.ref(
            "esg_hr_fleet.employee_commuting_factor", raise_if_not_found=False
        )
        if commuting_factor and commuting_factor in self:
            raise ValidationError(
                self.env._(
                    "The Employee Commuting emission factor is protected and cannot be "
                    "deleted while the ESG HR Fleet bridge is installed."
                )
            )
