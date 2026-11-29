# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The TCMB provider of the OCA currency rate update: fetches the daily bulletins of indicative
rates, stores them whole, and gives the OCA update the company's rates of the chosen kind."""
import logging
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from lxml import etree
from odoo import fields, models
from odoo.exceptions import UserError

from .tcmb_bulletin import TR_RATE_KINDS

_logger = logging.getLogger(__name__)

TR_TCMB_SERVICE = 'TR_TCMB'
TR_TCMB_BASE_URL = 'https://www.tcmb.gov.tr/kurlar/'
# the currencies of the bulletin (XDR last, without banknote rates)
TR_TCMB_CODES = (
    'USD', 'AUD', 'DKK', 'EUR', 'GBP', 'CHF', 'SEK', 'CAD', 'KWD', 'NOK', 'SAR', 'JPY', 'BGN',
    'RON', 'RUB', 'CNY', 'PKR', 'QAR', 'KRW', 'AZN', 'AED', 'XDR',
)
# element of the bulletin for each rate kind
TR_TCMB_TAGS = {
    'forex_buying': 'ForexBuying',
    'forex_selling': 'ForexSelling',
    'banknote_buying': 'BanknoteBuying',
    'banknote_selling': 'BanknoteSelling',
}


def tr_tcmb_url(day, today):
    """The address of the bulletin of ``day``: today.xml for today, else the day's file."""
    if day == today:
        return TR_TCMB_BASE_URL + 'today.xml'
    return f'{TR_TCMB_BASE_URL}{day:%Y%m}/{day:%d%m%Y}.xml'


def tr_tcmb_download(url):
    """The bytes of the file at ``url``, or None when it answers 404 (no bulletin that day)."""
    response = requests.get(url, timeout=20)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content


TR_TCMB_TZ = ZoneInfo('Europe/Istanbul')


def tr_tcmb_today():
    """Today in Türkiye, where the bulletins are dated (not the user's timezone)."""
    return datetime.now(TR_TCMB_TZ).date()


def _tr_amount(text):
    text = (text or '').strip()
    if not text:
        return 0.0
    amount = float(text)
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f'not a TCMB amount: {text!r}')
    return amount


def tr_tcmb_parse(content):
    """Read a bulletin: {'date', 'number', 'lines': [{'code', 'unit', <the four kinds>}]}.
    Parsed without entity expansion or network access."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        root = etree.fromstring(content, parser=parser)
    except etree.XMLSyntaxError as error:
        raise ValueError(f'not a TCMB bulletin: {error}') from error
    if root.tag != 'Tarih_Date' or not root.get('Tarih'):
        raise ValueError(f'not a TCMB bulletin: root element {root.tag!r}')
    try:
        return _tr_tcmb_read(root)
    except (TypeError, ValueError) as error:
        raise ValueError(f'not a TCMB bulletin: {error}') from error


def _tr_tcmb_read(root):
    lines = []
    for node in root.iterfind('Currency'):
        code = (node.get('CurrencyCode') or node.get('Kod') or '').strip().upper()
        if not code:
            continue
        unit = int((node.findtext('Unit') or '').strip() or 1)
        if unit <= 0:
            raise ValueError(f'unit {unit} of {code}')
        line = {'code': code, 'unit': unit}
        for kind, tag in TR_TCMB_TAGS.items():
            line[kind] = _tr_amount(node.findtext(tag))
        lines.append(line)
    return {
        'date': datetime.strptime(root.get('Tarih').strip(), '%d.%m.%Y').date(),
        'number': (root.get('Bulten_No') or '').strip(),
        'lines': lines,
    }


class ResCurrencyRateProvider(models.Model):
    _inherit = 'res.currency.rate.provider'

    service = fields.Selection(
        selection_add=[(TR_TCMB_SERVICE, 'Central Bank of the Republic of Türkiye (TCMB)')],
        ondelete={TR_TCMB_SERVICE: 'set default'},
    )
    tr_tcmb_rate_kind = fields.Selection(
        related='company_id.tr_tcmb_rate_kind', readonly=False)
    tr_tcmb_rate_day = fields.Selection(
        related='company_id.tr_tcmb_rate_day', readonly=False)

    def _get_supported_currencies(self):
        self.ensure_one()
        if self.service != TR_TCMB_SERVICE:
            return super()._get_supported_currencies()
        # the lira too, for a company whose currency is not the lira
        return [*TR_TCMB_CODES, 'TRY']

    def _obtain_rates(self, base_currency, currencies, date_from, date_to):
        self.ensure_one()
        if self.service != TR_TCMB_SERVICE:
            return super()._obtain_rates(base_currency, currencies, date_from, date_to)
        company = self.company_id
        shift = self._tr_tcmb_shift()
        content = {}
        for bulletin in self._tr_tcmb_fetch(date_from, date_to):
            rates = self._tr_tcmb_company_rates(
                bulletin, base_currency, currencies, company.tr_tcmb_rate_kind)
            if rates:
                content[(bulletin.date + shift).isoformat()] = rates
        return content

    def _tr_tcmb_shift(self):
        """Days between a bulletin's date and the date of the Community rate written for it.

        Odoo 20 converts a document of date X at the latest rate dated strictly before X
        (``res.currency._get_rates``). "Next day" therefore writes the rate under the bulletin's
        own date D (documents from D+1 use it); "same day" writes it under D-1, so that the
        documents of D already use the bulletin of D."""
        return timedelta(days=-1 if self.company_id.tr_tcmb_rate_day == 'same_day' else 0)

    def _schedule_last_successful_run(self, newest_date):
        # the OCA update remembers the newest rate date; remember the bulletin's date instead,
        # so that with "same day" the following run starts after that bulletin
        if self.service == TR_TCMB_SERVICE and newest_date:
            newest_date -= self._tr_tcmb_shift()
        return super()._schedule_last_successful_run(newest_date)

    def _schedule_next_run(self, newest_date):
        if self.service == TR_TCMB_SERVICE and newest_date:
            newest_date -= self._tr_tcmb_shift()
        return super()._schedule_next_run(newest_date)

    def _tr_tcmb_fetch(self, date_from, date_to):
        """Download and store the bulletins of the days from ``date_from`` to ``date_to``; a
        day answering 404 has no bulletin and is skipped; a file that is not a bulletin is
        reported on the provider and skipped. Returns the bulletins read."""
        today = tr_tcmb_today()
        day = fields.Date.to_date(date_from)
        last = min(fields.Date.to_date(date_to), today)
        bulletins = self.env['l10n.tr.tcmb.bulletin']
        while day <= last:
            url = tr_tcmb_url(day, today)
            content = tr_tcmb_download(url)
            if content is None:
                _logger.info('TCMB: no bulletin for %s', day)
            else:
                try:
                    parsed = tr_tcmb_parse(content)
                except ValueError as error:
                    _logger.warning('TCMB: %s for %s: %s', url, day, error)
                    # accounting managers only read providers; the OCA failure path posts too
                    self.sudo().message_post(body=self.env._(
                        'The TCMB file for %(day)s (%(url)s) is not a bulletin and was skipped: '
                        '%(error)s', day=day, url=url, error=error))
                else:
                    bulletins |= self._tr_tcmb_store(parsed)
            day += timedelta(days=1)
        return bulletins.sorted('date')

    def _tr_tcmb_store(self, parsed):
        """Create or update the bulletin of ``parsed``, kept as the file publishes it: the line
        of a currency the file no longer holds is removed; currencies unknown to the database
        are left out."""
        Bulletin = self.env['l10n.tr.tcmb.bulletin'].sudo()
        currencies = {
            currency.name: currency
            for currency in self.env['res.currency'].with_context(active_test=False).search(
                [('name', 'in', [line['code'] for line in parsed['lines']])])
        }
        bulletin = Bulletin.search([('date', '=', parsed['date'])], limit=1)
        if bulletin:
            bulletin.bulletin_number = parsed['number']
        else:
            bulletin = Bulletin.create(
                {'date': parsed['date'], 'bulletin_number': parsed['number']})
        existing = {line.currency_id.name: line for line in bulletin.rate_ids}
        published = {line['code'] for line in parsed['lines']}
        bulletin.rate_ids.filtered(lambda line: line.currency_id.name not in published).unlink()
        for line in parsed['lines']:
            currency = currencies.get(line['code'])
            if not currency:
                continue
            values = {'unit': line['unit'], **{kind: line[kind] for kind in TR_TCMB_TAGS}}
            if line['code'] in existing:
                existing[line['code']].write(values)
            else:
                values.update(bulletin_id=bulletin.id, currency_id=currency.id)
                self.env['l10n.tr.tcmb.rate'].sudo().create(values)
        return bulletin.with_env(self.env)

    def _tr_tcmb_company_rates(self, bulletin, base_currency, currencies, kind):
        """{currency code: units of it per one unit of ``base_currency``} from ``bulletin`` at
        ``kind``, through the lira; empty when the bulletin has no amount for the base."""
        if kind not in dict(TR_RATE_KINDS):
            raise UserError(self.env._('Unknown TCMB rate kind: %s', kind))
        lira = {line.currency_id.name: line._tr_lira_of(kind) for line in bulletin.sudo().rate_ids}
        lira['TRY'] = 1.0
        base_lira = lira.get(base_currency)
        if not base_lira:
            # raised so that the OCA update posts the failure on the provider
            raise UserError(self.env._(
                'The TCMB bulletin of %(date)s gives no %(kind)s rate for %(currency)s, the '
                'currency of the company.', date=bulletin.date,
                kind=dict(self.env['res.company']._fields['tr_tcmb_rate_kind']
                          ._description_selection(self.env))[kind],
                currency=base_currency))
        rates = {}
        for code in currencies:
            if code != base_currency and lira.get(code):
                rates[code] = base_lira / lira[code]
        return rates

