# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class FieldServiceSaleWorksheetLine(models.Model):
    _inherit = "sale.order.line"

    def _planning_slot_values(self):  # carry worksheet template to new shifts
        values = super()._planning_slot_values()
        template = self.product_id.product_tmpl_id.with_company(
            self.company_id
        ).worksheet_template_id
        if template:
            values["worksheet_template_id"] = template.id
        return values
