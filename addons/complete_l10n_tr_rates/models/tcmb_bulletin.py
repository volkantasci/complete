# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The daily bulletins of indicative rates of the Central Bank of the Republic of Türkiye (TCMB),
stored as published: one record per bulletin, one line per currency with its four amounts."""
from odoo import api, fields, models

# the four amounts of a bulletin line, in the order of the bulletin; the keys are the rates
# contract's rate kinds
TR_RATE_KINDS = [
    ('forex_buying', 'Forex Buying'),
    ('forex_selling', 'Forex Selling'),
    ('banknote_buying', 'Banknote Buying'),
    ('banknote_selling', 'Banknote Selling'),
]


class L10nTrTcmbBulletin(models.Model):
    _name = 'l10n.tr.tcmb.bulletin'
    _description = 'TCMB bulletin of indicative rates'
    _order = 'date desc'
    _rec_name = 'date'

    date = fields.Date(required=True, index=True, readonly=True,
                       help='The date printed on the bulletin.')
    bulletin_number = fields.Char(readonly=True)
    rate_ids = fields.One2many('l10n.tr.tcmb.rate', 'bulletin_id', string='Rates', readonly=True)
    rate_count = fields.Integer(compute='_compute_tr_rate_count', string='Currencies')

    _tr_bulletin_date_unique = models.Constraint(
        'UNIQUE(date)', 'There is one bulletin per date.')

    @api.depends('rate_ids')
    def _compute_tr_rate_count(self):
        for bulletin in self:
            bulletin.rate_count = len(bulletin.rate_ids)


class L10nTrTcmbRate(models.Model):
    _name = 'l10n.tr.tcmb.rate'
    _description = 'TCMB indicative rate of a currency'
    _order = 'date desc, currency_id'
    _rec_name = 'currency_id'

    bulletin_id = fields.Many2one('l10n.tr.tcmb.bulletin', string='Bulletin', required=True,
                                  ondelete='cascade', index=True, readonly=True)
    date = fields.Date(related='bulletin_id.date', store=True, index=True)
    currency_id = fields.Many2one('res.currency', string='Currency', required=True,
                                  readonly=True, index=True)
    unit = fields.Integer(default=1, readonly=True,
                          help='The amounts are the price in liras of this many units.')
    forex_buying = fields.Float(digits=(16, 6), readonly=True)
    forex_selling = fields.Float(digits=(16, 6), readonly=True)
    banknote_buying = fields.Float(digits=(16, 6), readonly=True)
    banknote_selling = fields.Float(digits=(16, 6), readonly=True)

    _tr_rate_currency_unique = models.Constraint(
        'UNIQUE(bulletin_id, currency_id)', 'A currency appears once in a bulletin.')

    @api.model
    def _tr_lira_per_unit(self, currency, on_date, kind):
        """The price in liras of one unit of ``currency`` at the ``kind`` rate of the latest
        bulletin dated on or before ``on_date`` (the bulletin date is taken literally). 1.0 for
        the lira; 0.0 without a bulletin, or when that bulletin lacks the currency or gives no
        amount of that kind (an earlier bulletin is not looked at)."""
        if kind not in dict(TR_RATE_KINDS):
            raise ValueError(f'unknown TCMB rate kind: {kind!r}')
        if currency.name == 'TRY':
            return 1.0
        bulletin = self.env['l10n.tr.tcmb.bulletin'].sudo().search(
            [('date', '<=', fields.Date.to_date(on_date))], order='date desc', limit=1)
        line = bulletin.rate_ids.filtered(lambda rate: rate.currency_id == currency)[:1]
        return line._tr_lira_of(kind) if line else 0.0

    def _tr_lira_of(self, kind):
        """One unit's price in liras at ``kind`` (0.0 when not published)."""
        self.ensure_one()
        amount = self[kind]
        if not amount or not self.unit:
            return 0.0
        # rounded so that 31.6512 for 100 yen reads 0.316512, not a float neighbour of it
        return round(amount / self.unit, 12)
