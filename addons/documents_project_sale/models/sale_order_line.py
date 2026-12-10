# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HubSaleOrderLineProjectDocs(models.Model):
    _inherit = "sale.order.line"

    def _timesheet_create_project(self):
        project = super()._timesheet_create_project()
        if project and project.sudo().documents_folder_id and self.order_id.partner_id:
            folder = project.sudo().documents_folder_id
            if not folder.partner_id:
                folder.with_context(no_document=True).write(
                    {"partner_id": self.order_id.partner_id.id}
                )
        return project
