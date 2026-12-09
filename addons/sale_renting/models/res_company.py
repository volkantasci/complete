# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class RentingCompany(models.Model):
    _inherit = "res.company"

    rental_resource_calendar_id = fields.Many2one(
        comodel_name="resource.calendar",
        string="Rental Calendar",
        check_company=True,
        help="Working schedule consulted when suggesting default pickup and return dates.",
    )

    def init(self) -> None:
        super().init()
        self.env.cr.execute(
            """
            UPDATE res_company
               SET rental_resource_calendar_id = resource_calendar_id
             WHERE rental_resource_calendar_id IS NULL
               AND resource_calendar_id IS NOT NULL
            """
        )

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        companies = super().create(vals_list)
        for company, vals in zip(companies, vals_list, strict=True):
            if not vals.get("rental_resource_calendar_id") and company.resource_calendar_id:
                company.rental_resource_calendar_id = company.resource_calendar_id
        return companies
