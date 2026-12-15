# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceCompany(models.Model):
    _inherit = "res.company"

    field_service_travel_fees_mode = fields.Selection(  # travel fee mode
        selection=[("fixed", "Fixed Fee"), ("distance", "Distance-Based")],
        string="Travel Fees Mode",
        default="fixed",
    )
    travel_time_invoicing_product_id = fields.Many2one(
        "product.template",
        string="Travel Fees Product",
        check_company=True,
        domain=[("type", "=", "service")],
        ondelete="restrict",
    )
    planning_project_id = fields.Many2one(  # timesheet project
        "project.project",
        string="Timesheet Project",
        check_company=True,
        domain=[("allow_timesheets", "=", True)],
        ondelete="set null",
    )
