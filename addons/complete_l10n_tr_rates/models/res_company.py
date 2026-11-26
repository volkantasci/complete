# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

from .tcmb_bulletin import TR_RATE_KINDS


class ResCompany(models.Model):
    _inherit = 'res.company'

    tr_tcmb_rate_kind = fields.Selection(
        TR_RATE_KINDS, string='TCMB rate kind', default='forex_buying', required=True,
        help='Which of the four amounts of the TCMB bulletin gives the company\'s currency '
             'rates.')
    tr_tcmb_rate_day = fields.Selection(
        [('same_day', 'Same day: the bulletin of a day gives the rate of that day'),
         ('next_day', 'Next day: a document uses the bulletin of the previous working day')],
        string='TCMB rate day', default='next_day', required=True,
        help='The bulletin is announced at 15:30. "Next day": a document of date X is valued at '
             'the bulletin of the last working day before X. "Same day": a document of date '
             'X is valued at the bulletin dated X.')
