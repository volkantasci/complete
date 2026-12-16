# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceTechnician(models.Model):
    _inherit = "hr.employee"

    timesheet_product_id = fields.Many2one(
        "product.product",
        string="Timesheet Product",
        groups="hr.group_hr_user",
        check_company=True,
        help="Service product recorded on field timesheets for this technician.",
    )
