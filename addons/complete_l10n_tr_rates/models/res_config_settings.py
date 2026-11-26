# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tr_tcmb_rate_kind = fields.Selection(related='company_id.tr_tcmb_rate_kind', readonly=False)
    tr_tcmb_rate_day = fields.Selection(related='company_id.tr_tcmb_rate_day', readonly=False)
