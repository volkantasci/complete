# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceBillingSettings(models.TransientModel):
    _inherit = "res.config.settings"

    field_service_travel_fees_mode = fields.Selection(
        related="company_id.field_service_travel_fees_mode",
        readonly=False,
        string="Travel Fee Mode",
    )
    travel_time_invoicing_product_id = fields.Many2one(
        related="company_id.travel_time_invoicing_product_id",
        readonly=False,
        string="Travel Product",
    )
    planning_project_id = fields.Many2one(
        related="company_id.planning_project_id",
        readonly=False,
        string="Timesheet Project",
    )
