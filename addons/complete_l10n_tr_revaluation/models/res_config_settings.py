# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tr_reval_prefixes = fields.Char(related='company_id.tr_reval_prefixes', readonly=False)
    tr_reval_cash_prefixes = fields.Char(related='company_id.tr_reval_cash_prefixes',
                                         readonly=False)
    tr_reval_account_warning = fields.Char(related='company_id.tr_reval_account_warning')
