# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class MpsStockRule(models.Model):
    _inherit = 'stock.rule'

    def _make_po_get_domain(self, company_id, values, partner):
        domain = super()._make_po_get_domain(company_id, values, partner)
        if self.env.context.get('skip_lead_time') and values.get('date_planned'):
            planned = fields.Datetime.to_datetime(values['date_planned'])
            day_start = fields.Datetime.to_datetime(planned.date())
            domain += (('date_planned_mps', '=', day_start),)
        return domain