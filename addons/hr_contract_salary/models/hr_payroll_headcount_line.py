# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)


class OfferHeadcountRow(odoo_models.Model):
    _inherit = "hr.payroll.headcount.line"

    employer_cost = odoo_fields.Monetary(
        string='Employer Cost',
        compute="_compute_employer_cost",
        currency_field="currency_id",
    )

    @odoo_api.depends("version_id", "wage_on_payroll")
    def _compute_employer_cost(self):
        for line in self:
            version = line.version_id
            cost = 0.0
            if version:
                final_cost = (
                    getattr(version, "final_yearly_costs", 0.0) or 0.0
                )
                if final_cost:
                    cost = final_cost / 12.0
                else:
                    cost = line.wage_on_payroll or 0.0
            line.employer_cost = cost
