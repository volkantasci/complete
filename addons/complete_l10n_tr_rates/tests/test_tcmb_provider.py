# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The TCMB provider on recorded bulletins (tests/data), the HTTP fetch patched: never the
network. 25.11.2026 is the recorded bulletin; 20, 23 and 24.11.2026 are made-up fixtures; 21 and
22.11.2026 (a weekend) answer 404."""
import pathlib
from datetime import date
from unittest import mock

from freezegun import freeze_time
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models import tcmb_provider

DATA = pathlib.Path(__file__).parent / 'data'
URLS = {
    f'https://www.tcmb.gov.tr/kurlar/202611/{day}112026.xml': f'tcmb_{day}112026.xml'
    for day in ('20', '23', '24', '25')
}


def tr_fake_download(today_file=None, served=None):
    """A stand-in for the HTTP fetch: the recorded files by address, None (404) otherwise;
    ``served`` maps an address to bytes answered instead."""
    calls = []

    def download(url):
        calls.append(url)
        if served and url in served:
            return served[url]
        if url.endswith('/today.xml'):
            name = today_file
        else:
            name = URLS.get(url)
        return (DATA / name).read_bytes() if name else None

    return download, calls


def tr_load(provider, date_from, date_to, today_file=None, served=None):
    """Run the OCA "Update Rates Now" wizard on ``provider`` with the fetch patched."""
    download, calls = tr_fake_download(today_file, served)
    with mock.patch.object(tcmb_provider, 'tr_tcmb_download', side_effect=download):
        wizard = provider.env['res.currency.rate.update.wizard'].create({
            'date_from': date_from, 'date_to': date_to, 'provider_ids': [(6, 0, provider.ids)]})
        wizard.action_update()
    return calls


@tagged('post_install', '-at_install')
class TestTcmbProvider(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Currency = cls.env['res.currency'].with_context(active_test=False)
        cls.usd, cls.eur, cls.jpy, cls.lira = (
            cls.env.ref(f'base.{code}') for code in ('USD', 'EUR', 'JPY', 'TRY'))
        (cls.usd | cls.eur | cls.jpy | cls.lira).active = True
        # XDR is not a Community currency: a user creates it to follow the SDR
        cls.xdr = Currency.search([('name', '=', 'XDR')]) or Currency.create(
            {'name': 'XDR', 'symbol': 'SDR', 'rounding': 0.01})
        cls.xdr.active = True
        cls.company = cls.env['res.company'].create(
            {'name': 'TR rates lira', 'currency_id': cls.lira.id})
        cls.provider = cls.env['res.currency.rate.provider'].create({
            'company_id': cls.company.id, 'service': 'TR_TCMB',
            'currency_ids': [(6, 0, (cls.usd | cls.eur | cls.jpy | cls.xdr).ids)]})
        cls.Bulletin = cls.env['l10n.tr.tcmb.bulletin']
        cls.Rate = cls.env['l10n.tr.tcmb.rate']

    def community_rate(self, currency, day, company=None):
        return self.env['res.currency.rate'].search([
            ('company_id', '=', (company or self.company).id),
            ('currency_id', '=', currency.id), ('name', '=', day)])

    def lira_of(self, currency, day, company=None):
        """The price in the company currency of one unit of ``currency`` for a document dated
        ``day``, as Odoo converts it."""
        company = company or self.company
        return currency._get_conversion_rate(currency, company.currency_id, company, day)

    def test_bulletin_stored_exactly(self):
        """The recorded bulletin of 25.11.2026: number, units, the four amounts."""
        self.company.tr_tcmb_rate_day = 'same_day'
        calls = tr_load(self.provider, date(2026, 11, 25), date(2026, 11, 25))
        self.assertEqual(calls, ['https://www.tcmb.gov.tr/kurlar/202611/25112026.xml'])
        bulletin = self.Bulletin.search([('date', '=', '2026-11-25')])
        self.assertEqual(bulletin.bulletin_number, '2026/222')
        self.assertEqual(bulletin.rate_count, 4)
        lines = {line.currency_id.name: line for line in bulletin.rate_ids}
        expected = {
            'USD': (1, 50.5531, 50.6441, 50.5177, 50.7201),
            'EUR': (1, 55.2971, 55.3967, 55.2583, 55.4798),
            'JPY': (100, 31.6512, 31.8607, 31.5340, 31.9818),
            'XDR': (1, 68.9012, 69.2116, 0.0, 0.0),
        }
        for code, values in expected.items():
            line = lines[code]
            self.assertEqual(
                (line.unit, line.forex_buying, line.forex_selling, line.banknote_buying,
                 line.banknote_selling), values, code)
            self.assertEqual(line.date, date(2026, 11, 25))

    def test_community_rates_lira_company(self):
        """1 USD = 50.5531 TRY, 1 EUR = 55.2971 TRY, 1 JPY = 0.316512 TRY (100 yen for
        31.6512): Odoo's rate is the units of the currency per lira. With "next day" the rate
        is dated the bulletin's day and converts the documents of the following day."""
        tr_load(self.provider, date(2026, 11, 25), date(2026, 11, 25))
        day, document_day = date(2026, 11, 25), date(2026, 11, 26)
        for currency, lira in ((self.usd, 50.5531), (self.eur, 55.2971), (self.jpy, 0.316512),
                               (self.xdr, 68.9012)):
            rate = self.community_rate(currency, day)
            self.assertEqual(len(rate), 1, currency.name)
            self.assertAlmostEqual(rate.rate, 1 / lira, places=12)
            self.assertAlmostEqual(rate.inverse_company_rate, lira, places=9)
            self.assertAlmostEqual(self.lira_of(currency, document_day), lira, places=9)
            self.assertEqual(rate.provider_id, self.provider)
        self.assertAlmostEqual(
            self.usd._convert(1000.0, self.lira, self.company, document_day), 50553.10)
        self.assertAlmostEqual(
            self.jpy._convert(10000.0, self.lira, self.company, document_day), 3165.12)

    def test_lira_per_unit(self):
        """The contract's price of one unit, by bulletin date taken literally."""
        tr_load(self.provider, date(2026, 11, 20), date(2026, 11, 25))
        rate = self.Rate._tr_lira_per_unit
        self.assertEqual(rate(self.jpy, date(2026, 11, 25), 'forex_buying'), 0.316512)
        self.assertEqual(rate(self.jpy, date(2026, 11, 25), 'banknote_selling'), 0.319818)
        self.assertEqual(rate(self.usd, date(2026, 11, 25), 'forex_selling'), 50.6441)
        self.assertEqual(rate(self.eur, date(2026, 11, 25), 'banknote_buying'), 55.2583)
        # the weekend carries Friday's bulletin; the day setting is not applied
        self.company.tr_tcmb_rate_day = 'next_day'
        self.assertEqual(rate(self.usd, date(2026, 11, 22), 'forex_buying'), 50.4)
        self.assertEqual(rate(self.usd, date(2026, 11, 23), 'forex_buying'), 50.45)
        self.assertEqual(rate(self.usd, date(2026, 11, 19), 'forex_buying'), 0.0)
        self.assertEqual(rate(self.xdr, date(2026, 11, 25), 'banknote_buying'), 0.0)
        self.assertEqual(rate(self.xdr, date(2026, 11, 25), 'forex_buying'), 68.9012)
        self.assertEqual(rate(self.lira, date(2026, 11, 19), 'forex_buying'), 1.0)

    def test_day_without_bulletin(self):
        """A day answering 404 stores nothing and fails nothing."""
        calls = tr_load(self.provider, date(2026, 11, 21), date(2026, 11, 21))
        self.assertEqual(calls, ['https://www.tcmb.gov.tr/kurlar/202611/21112026.xml'])
        self.assertFalse(self.Bulletin.search([('date', '=', '2026-11-21')]))
        self.assertFalse(self.env['res.currency.rate'].search(
            [('company_id', '=', self.company.id)]))
        self.assertFalse(self.provider.message_ids.filtered(
            lambda m: 'failed' in (m.body or '')))

    def test_weekend_range_next_day(self):
        """Friday 20 to Monday 23 with the default "next day": Odoo converts a document at the
        last rate dated before it, so Friday's bulletin (rate dated 20) values the documents of
        Saturday to Monday and Monday's bulletin those of Tuesday on."""
        self.assertEqual(self.company.tr_tcmb_rate_day, 'next_day')
        calls = tr_load(self.provider, date(2026, 11, 20), date(2026, 11, 23))
        self.assertEqual(len(calls), 4)
        self.assertEqual(self.Bulletin.search([('date', '>=', '2026-11-20'),
                                               ('date', '<=', '2026-11-23')]).mapped('date'),
                         [date(2026, 11, 23), date(2026, 11, 20)])
        rates = self.env['res.currency.rate'].search([('company_id', '=', self.company.id),
                                                      ('currency_id', '=', self.usd.id)])
        self.assertEqual(rates.mapped('name'), [date(2026, 11, 23), date(2026, 11, 20)])
        for day in (21, 22, 23):
            self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, day)), 50.4, places=9)
            self.assertAlmostEqual(self.lira_of(self.jpy, date(2026, 11, day)), 0.315, places=9)
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 24)), 50.45, places=9)
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 25)), 50.45, places=9)

    def test_weekend_range_same_day(self):
        """The same range with "same day": the documents of D use the bulletin of D (the rate
        is dated D-1, as Odoo converts at the last rate dated before the document)."""
        self.company.tr_tcmb_rate_day = 'same_day'
        tr_load(self.provider, date(2026, 11, 20), date(2026, 11, 23))
        rates = self.env['res.currency.rate'].search([('company_id', '=', self.company.id),
                                                      ('currency_id', '=', self.eur.id)])
        self.assertEqual(rates.mapped('name'), [date(2026, 11, 22), date(2026, 11, 19)])
        for day, lira in ((20, 55.1), (21, 55.1), (22, 55.1), (23, 55.2), (24, 55.2)):
            self.assertAlmostEqual(self.lira_of(self.eur, date(2026, 11, day)), lira, places=9)

    def test_next_day_on_25(self):
        """With "next day" a document of the 25th uses the bulletin of the 24th, one of the
        26th the bulletin of the 25th."""
        tr_load(self.provider, date(2026, 11, 24), date(2026, 11, 25))
        self.assertAlmostEqual(
            self.community_rate(self.usd, date(2026, 11, 24)).inverse_company_rate, 50.5,
            places=9)
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 25)), 50.5, places=9)
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 26)), 50.5531, places=9)

    def test_same_day_on_25(self):
        """With "same day" a document of the 25th uses the bulletin of the 25th."""
        self.company.tr_tcmb_rate_day = 'same_day'
        tr_load(self.provider, date(2026, 11, 24), date(2026, 11, 25))
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 24)), 50.5, places=9)
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 25)), 50.5531, places=9)
        self.assertAlmostEqual(self.lira_of(self.jpy, date(2026, 11, 25)), 0.316512, places=9)
        self.assertAlmostEqual(
            self.community_rate(self.usd, date(2026, 11, 24)).inverse_company_rate, 50.5531,
            places=9)

    def test_rate_kinds(self):
        """Each of the four kinds feeds Odoo's rates; the bulletin keeps all four."""
        day = date(2026, 11, 25)
        expected = {
            'forex_buying': (50.5531, 0.316512, 68.9012),
            'forex_selling': (50.6441, 0.318607, 69.2116),
            'banknote_buying': (50.5177, 0.31534, None),
            'banknote_selling': (50.7201, 0.319818, None),
        }
        for kind, (usd, jpy, xdr) in expected.items():
            self.env['res.currency.rate'].search([('company_id', '=', self.company.id)]).unlink()
            self.company.tr_tcmb_rate_kind = kind
            tr_load(self.provider, day, day)
            self.assertAlmostEqual(self.community_rate(self.usd, day).inverse_company_rate, usd,
                                   places=9, msg=kind)
            self.assertAlmostEqual(self.community_rate(self.jpy, day).inverse_company_rate, jpy,
                                   places=9, msg=kind)
            xdr_rate = self.community_rate(self.xdr, day)
            if xdr is None:
                # no banknote rate for XDR: no Community rate either
                self.assertFalse(xdr_rate, kind)
            else:
                self.assertAlmostEqual(xdr_rate.inverse_company_rate, xdr, places=9, msg=kind)
        self.assertEqual(self.Bulletin.search_count([('date', '=', day)]), 1)

    def test_company_in_euro(self):
        """A company in euro gets its rates through the lira: USD = (TRY per USD) / (TRY per
        EUR), TRY = 1 / (TRY per EUR)."""
        company = self.env['res.company'].create({'name': 'TR rates euro',
                                                  'currency_id': self.eur.id})
        provider = self.env['res.currency.rate.provider'].create({
            'company_id': company.id, 'service': 'TR_TCMB',
            'currency_ids': [(6, 0, (self.usd | self.jpy | self.lira).ids)]})
        day, document_day = date(2026, 11, 25), date(2026, 11, 26)
        tr_load(provider, day, day)
        self.assertAlmostEqual(self.community_rate(self.lira, day, company).rate, 55.2971,
                               places=9)
        self.assertAlmostEqual(self.community_rate(self.usd, day, company).rate,
                               55.2971 / 50.5531, places=12)
        self.assertAlmostEqual(self.lira_of(self.usd, document_day, company),
                               50.5531 / 55.2971, places=12)
        self.assertAlmostEqual(self.lira_of(self.jpy, document_day, company),
                               0.316512 / 55.2971, places=12)
        self.assertAlmostEqual(self.lira_of(self.lira, document_day, company), 1 / 55.2971,
                               places=12)
        self.assertFalse(self.community_rate(self.eur, day, company))

    def test_today_and_schedule(self):
        """Today's bulletin is read from today.xml; the scheduled update remembers the last
        bulletin date, not the date of the rate written for it."""
        with freeze_time('2026-11-25 16:00:00'):
            calls = tr_load(self.provider, date(2026, 11, 25), date(2026, 11, 25),
                            today_file='tcmb_25112026.xml')
            self.assertEqual(calls, ['https://www.tcmb.gov.tr/kurlar/today.xml'])
            download, _calls = tr_fake_download('tcmb_25112026.xml')
            with mock.patch.object(tcmb_provider, 'tr_tcmb_download', side_effect=download):
                self.provider.with_context(scheduled=True)._update(
                    date(2026, 11, 23), date(2026, 11, 25))
        self.assertEqual(self.provider.last_successful_run, date(2026, 11, 25))
        rate = self.community_rate(self.usd, date(2026, 11, 25))
        self.assertAlmostEqual(rate.inverse_company_rate, 50.5531, places=9)
        self.assertEqual(self.Bulletin.search([('date', '=', '2026-11-25')]).bulletin_number,
                         '2026/222')

    def test_schedule_same_day(self):
        """With "same day" the rate of the 25th's bulletin is dated the 24th; the scheduled
        update still remembers the 25th."""
        self.company.tr_tcmb_rate_day = 'same_day'
        download, _calls = tr_fake_download()
        with mock.patch.object(tcmb_provider, 'tr_tcmb_download', side_effect=download):
            self.provider.with_context(scheduled=True)._update(
                date(2026, 11, 23), date(2026, 11, 25))
        self.assertEqual(self.provider.last_successful_run, date(2026, 11, 25))
        self.assertEqual(self.provider.next_run, date(2026, 11, 26))

    def test_reload_updates_lines(self):
        """Loading a bulletin again keeps one bulletin and one line per currency."""
        day = date(2026, 11, 25)
        tr_load(self.provider, day, day)
        tr_load(self.provider, day, day)
        bulletin = self.Bulletin.search([('date', '=', day)])
        self.assertEqual(len(bulletin), 1)
        self.assertEqual(len(bulletin.rate_ids), 4)

    def test_reload_drops_a_currency_the_file_no_longer_holds(self):
        """The bulletin is kept as the file publishes it: a day loaded again from a file without
        the yen loses its yen line, the other lines take the file's amounts. The Community rate
        written earlier from the yen line stays (removed by hand, as after a settings change)."""
        day = date(2026, 11, 25)
        tr_load(self.provider, day, day)
        recorded = (DATA / 'tcmb_25112026.xml').read_bytes()
        start = recorded.index(b'<Currency CrossOrder="5" Kod="JPY"')
        end = recorded.index(b'</Currency>', start) + len(b'</Currency>')
        without_yen = (recorded[:start] + recorded[end:]).replace(b'50.5531', b'50.5600')
        url = 'https://www.tcmb.gov.tr/kurlar/202611/25112026.xml'
        tr_load(self.provider, day, day, served={url: without_yen})
        bulletin = self.Bulletin.search([('date', '=', day)])
        self.assertEqual(len(bulletin), 1)
        self.assertEqual(sorted(bulletin.rate_ids.mapped('currency_id.name')),
                         ['EUR', 'USD', 'XDR'])
        self.assertEqual(bulletin.rate_count, 3)
        self.assertFalse(self.Rate.search([('date', '=', day), ('currency_id', '=', self.jpy.id)]))
        usd = bulletin.rate_ids.filtered(lambda line: line.currency_id == self.usd)
        self.assertEqual((usd.unit, usd.forex_buying, usd.forex_selling), (1, 50.56, 50.6441))
        self.assertEqual(self.Rate._tr_lira_per_unit(self.jpy, day, 'forex_buying'), 0.0)
        self.assertAlmostEqual(self.community_rate(self.usd, day).rate, 1 / 50.56, places=12)
        self.assertAlmostEqual(self.community_rate(self.jpy, day).rate, 1 / 0.316512, places=12)

    def test_parse_with_declaration(self):
        """The real file starts with its XML declaration (the recorded files carry the project
        header instead): read the same."""
        recorded = (DATA / 'tcmb_25112026.xml').read_bytes()
        body = recorded[recorded.index(b'<?xml-stylesheet'):]
        real = b'<?xml version="1.0" encoding="UTF-8"?>\n' + body
        self.assertEqual(tcmb_provider.tr_tcmb_parse(real), tcmb_provider.tr_tcmb_parse(recorded))
        parsed = tcmb_provider.tr_tcmb_parse(real)
        self.assertEqual((parsed['date'], parsed['number']), (date(2026, 11, 25), '2026/222'))
        self.assertEqual(parsed['lines'][2], {
            'code': 'JPY', 'unit': 100, 'forex_buying': 31.6512, 'forex_selling': 31.8607,
            'banknote_buying': 31.534, 'banknote_selling': 31.9818})

    def test_parse_refuses_entities(self):
        """An entity declared in the file is not expanded."""
        content = (b'<?xml version="1.0"?><!DOCTYPE t [<!ENTITY big "999">]>'
                   b'<Tarih_Date Tarih="25.11.2026" Bulten_No="x"><Currency CurrencyCode="USD">'
                   b'<Unit>1</Unit><ForexBuying>&big;</ForexBuying></Currency></Tarih_Date>')
        parsed = tcmb_provider.tr_tcmb_parse(content)
        self.assertEqual(parsed['lines'][0]['forex_buying'], 0.0)
        with self.assertRaises(ValueError):
            tcmb_provider.tr_tcmb_parse(b'<html><body>Service unavailable</body></html>')

    def test_parse_refuses_non_finite(self):
        """nan, inf and negative amounts are not a bulletin."""
        recorded = (DATA / 'tcmb_25112026.xml').read_bytes()
        for bad in (b'nan', b'inf', b'-1.5'):
            with self.assertRaises(ValueError, msg=bad):
                tcmb_provider.tr_tcmb_parse(recorded.replace(b'50.5531', bad))

    def test_range_survives_a_bad_file(self):
        """A day answering 200 with something that is not a bulletin is reported on the
        provider and skipped; the other days of the range load."""
        bad = 'https://www.tcmb.gov.tr/kurlar/202611/24112026.xml'
        tr_load(self.provider, date(2026, 11, 23), date(2026, 11, 25),
                served={bad: b'<html><body>Service unavailable</body></html>'})
        self.assertEqual(self.Bulletin.search([('date', '>=', '2026-11-23')]).mapped('date'),
                         [date(2026, 11, 25), date(2026, 11, 23)])
        self.assertAlmostEqual(self.lira_of(self.usd, date(2026, 11, 26)), 50.5531, places=9)
        bodies = ' '.join(self.provider.message_ids.mapped('body'))
        self.assertIn('is not a bulletin and was skipped', bodies)
        self.assertIn('24112026.xml', bodies)
        # a nan amount is refused the same way
        nan = (DATA / 'tcmb_24112026.xml').read_bytes().replace(b'50.5000', b'NaN')
        tr_load(self.provider, date(2026, 11, 24), date(2026, 11, 24), served={bad: nan})
        self.assertFalse(self.Bulletin.search([('date', '=', '2026-11-24')]))

    def test_company_currency_not_in_bulletin(self):
        """A bulletin without the company currency's rate fails the update with a message on
        the provider (the OCA update catches the error) and writes no rate."""
        chf = self.env.ref('base.CHF')
        chf.active = True
        company = self.env['res.company'].create({'name': 'TR rates franc',
                                                  'currency_id': chf.id})
        provider = self.env['res.currency.rate.provider'].create({
            'company_id': company.id, 'service': 'TR_TCMB',
            'currency_ids': [(6, 0, (self.usd | self.lira).ids)]})
        tr_load(provider, date(2026, 11, 25), date(2026, 11, 25))
        self.assertFalse(self.env['res.currency.rate'].search([('company_id', '=', company.id)]))
        bodies = ' '.join(provider.message_ids.mapped('body'))
        self.assertIn('failed to obtain data', bodies)
        self.assertIn('gives no Forex Buying rate for CHF', bodies)
        # the bulletin itself is stored all the same
        self.assertTrue(self.Bulletin.search([('date', '=', '2026-11-25')]))

    def test_lira_per_unit_latest_bulletin_only(self):
        """The latest bulletin on or before the date is read; a currency it lacks gives 0.0,
        not an earlier bulletin's amount."""
        tr_load(self.provider, date(2026, 11, 23), date(2026, 11, 23))
        self.Bulletin.create({'date': '2026-11-24', 'bulletin_number': 'test',
                              'rate_ids': [(0, 0, {'currency_id': self.usd.id, 'unit': 1,
                                                   'forex_buying': 50.5})]})
        rate = self.Rate._tr_lira_per_unit
        self.assertEqual(rate(self.jpy, date(2026, 11, 23), 'forex_buying'), 0.316)
        self.assertEqual(rate(self.jpy, date(2026, 11, 24), 'forex_buying'), 0.0)
        self.assertEqual(rate(self.jpy, date(2026, 11, 30), 'forex_buying'), 0.0)
        self.assertEqual(rate(self.usd, date(2026, 11, 24), 'forex_selling'), 0.0)
        self.assertEqual(rate(self.usd, date(2026, 11, 30), 'forex_buying'), 50.5)

    def test_today_in_istanbul(self):
        """today.xml is chosen by the date in Türkiye: at 22:30 UTC on the 24th it is already
        the 25th in Istanbul, whatever the user's timezone."""
        self.env.user.tz = 'America/New_York'
        with freeze_time('2026-11-24 22:30:00'):
            calls = tr_load(self.provider, date(2026, 11, 24), date(2026, 11, 25),
                            today_file='tcmb_25112026.xml')
        self.assertEqual(calls, ['https://www.tcmb.gov.tr/kurlar/202611/24112026.xml',
                                 'https://www.tcmb.gov.tr/kurlar/today.xml'])
        self.assertTrue(self.Bulletin.search([('date', '=', '2026-11-25')]))

    def test_accountants_read_only(self):
        """Accounting managers read the bulletins but cannot change the published amounts."""
        tr_load(self.provider, date(2026, 11, 25), date(2026, 11, 25))
        manager = self.env['res.users'].create({
            'name': 'TR rates manager', 'login': 'tr_rates_manager',
            'group_ids': [(6, 0, [self.env.ref('account.group_account_manager').id])]})
        line = self.Rate.with_user(manager).search([('date', '=', '2026-11-25'),
                                                    ('currency_id', '=', self.usd.id)])
        self.assertEqual(line.forex_buying, 50.5531)
        with self.assertRaises(AccessError):
            line.write({'forex_buying': 1.0})
        with self.assertRaises(AccessError):
            line.bulletin_id.unlink()
        with self.assertRaises(AccessError):
            self.Bulletin.with_user(manager).create({'date': '2026-12-01'})
