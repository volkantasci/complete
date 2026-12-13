# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    @api.model
    def _pre_reload_data(self, company, template_data, data, force_create=True):
        """Hook called before chart data is reloaded.

        Preserve the fiscal category already assigned by the user on an
        existing account when the reload does not redefine it, and drop
        fiscal rate rows that would duplicate an existing date_from on the
        same account.
        """
        Account = self.env['account.account'].with_company(company)
        rows = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
        for vals in rows:
            if not isinstance(vals, dict):
                continue
            code = vals.get('code')
            if not code:
                continue
            existing = Account.search([('code', '=', code)], limit=1)
            if not existing:
                continue
            # Keep the user-assigned fiscal category when the template does
            # not explicitly redefine it.
            if 'fiscal_category_id' in vals and not vals.get('fiscal_category_id'):
                if existing.fiscal_category_id:
                    vals['fiscal_category_id'] = existing.fiscal_category_id.id
                else:
                    vals.pop('fiscal_category_id')
            # Avoid duplicating rate rows sharing an already stored date_from.
            rate_key = 'rate_ids' if 'rate_ids' in vals else 'fiscal_rate_ids'
            rate_vals = vals.get(rate_key)
            if rate_vals:
                existing_dates = set(existing.rate_ids.mapped('date_from'))
                deduped = []
                for line in rate_vals:
                    if isinstance(line, dict) and line.get('date_from') in existing_dates:
                        continue
                    deduped.append(line)
                if deduped:
                    vals[rate_key] = deduped
                else:
                    vals.pop(rate_key)
        return super()._pre_reload_data(
            company, template_data, data, force_create=force_create,
        )
