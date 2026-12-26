# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.tools import SQL


class PublisherWarrantyContract(models.AbstractModel):
    _inherit = "publisher_warranty.contract"

    @api.model
    def _get_activity_filters(self):
        activity_queries = super()._get_activity_filters()
        activity_queries.append(
            SQL(
                "EXISTS (SELECT 1 FROM mrp_workorder_assigned_employee_rel rel "
                "WHERE rel.employee_id = employee.id)"
            )
        )
        return activity_queries
