# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  # mps-clean


class MpsStockRule(models.Model):  # mps-clean
    _inherit = 'stock.rule'

    def _make_po_get_domain(self, company_id, values, partner):  # mps-clean
        domain = super()._make_po_get_domain(company_id, values, partner)  # mps-clean
        if self.env.context.get('skip_lead_time') and values.get('date_planned'):  # mps-clean
            planned = fields.Datetime.to_datetime(values['date_planned'])  # mps-clean
            day_start = fields.Datetime.to_datetime(planned.date())  # mps-clean
            domain += (('date_planned_mps', '=', day_start),)  # mps-clean
        return domain
