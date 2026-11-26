# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestInstall(TransactionCase):
    def test_module_installed(self):
        module = self.env['ir.module.module'].search([('name', '=', 'complete_l10n_tr_rates')])
        self.assertEqual(module.state, 'installed')

    def test_contract(self):
        """The rates contract: the two models, the company fields and their defaults."""
        company = self.env['res.company'].create({'name': 'TR contract'})
        self.assertEqual(company.tr_tcmb_rate_kind, 'forex_buying')
        self.assertEqual(company.tr_tcmb_rate_day, 'next_day')
        usd = self.env.ref('base.USD')
        bulletin = self.env['l10n.tr.tcmb.bulletin'].create({
            'date': '2026-11-25', 'bulletin_number': '2026/222',
            'rate_ids': [(0, 0, {'currency_id': usd.id, 'unit': 1, 'forex_buying': 50.5531})]})
        self.assertEqual(bulletin.rate_ids.date.isoformat(), '2026-11-25')
        Rate = self.env['l10n.tr.tcmb.rate']
        self.assertEqual(Rate._tr_lira_per_unit(usd, '2026-11-26', 'forex_buying'), 50.5531)
        self.assertEqual(Rate._tr_lira_per_unit(usd, '2026-11-24', 'forex_buying'), 0.0)
        self.assertEqual(Rate._tr_lira_per_unit(usd, '2026-11-25', 'banknote_buying'), 0.0)
        self.assertEqual(Rate._tr_lira_per_unit(self.env.ref('base.TRY'), '2026-11-24',
                                                'forex_selling'), 1.0)
