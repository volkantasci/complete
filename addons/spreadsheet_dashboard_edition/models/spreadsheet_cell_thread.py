# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class DashboardCommentThread(models.Model):
    _inherit = "spreadsheet.cell.thread"

    dashboard_id = fields.Many2one(
        comodel_name="spreadsheet.dashboard",
        index=True,
        ondelete="cascade",
        readonly=True,
        string="Dashboard",
    )

    @api.model
    def _get_record_fields(self):
        return super()._get_record_fields() + ("dashboard_id",)
