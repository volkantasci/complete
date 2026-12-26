# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand browser checks and screenshots for the Intrastat warning stack (spec S1).

Skipped unless ``INTRASTAT_SCREENS`` is set. Run on a database where
``account_intrastat`` is installed, with a folder mounted and passed to
``--screenshots``::

    podman compose -f docker/compose.yaml run --rm -e INTRASTAT_SCREENS=1 \
        -v ./.cache/intrastat_screens:/mnt/shots odoo \
        odoo -d <db> -i account_intrastat --test-tags intrastat_screens \
        --screenshots /mnt/shots --stop-after-init

The test seeds its own EU company and current-month invoices, asserts the
delivered warning banners and their drill-down lists in a real browser, and
captures the goods warning stack at 1600x900 light, 390x844 mobile and
1600x900 dark.
"""
import base64
import json
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo import Command, fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "INTRASTAT_SCREENS"
MARK = "INTRASTAT_SHOT "
REPORT_URL = "/odoo/action-account_intrastat.action_account_report_intrastat"

WAIT_FOR = """
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
        try { if (pred()) return; } catch (e) { /* not ready */ }
        await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
};
const bannerText = (b) => (b.textContent || '').replace(/\\s+/g, ' ').trim();
const banners = () => [...document.querySelectorAll('.o_ar_banners .o_ar_banner')];
const findBanner = (needle) => banners().find((b) => bannerText(b).includes(needle));
"""

SHOT_JS = """
(async () => {
    __WAIT_FOR__
    await sleep(900);
    console.log(__MARK__);
    await sleep(1400);
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""

CHECK_WARNINGS_JS = """
(async () => {
    __WAIT_FOR__
    await until(() => banners().length >= 7, 'warning and info banners');
    const rows = banners().map(bannerText);
    const expected = [
        'no transaction code',
        'no country of origin',
        'no transport mode',
        'no VAT number recorded',
        'no weight configured',
        'no matching Intrastat code',
    ];
    for (const needle of expected) {
        if (!findBanner(needle)) {
            throw new Error('missing banner: ' + needle + ' :: ' + rows.join(' | '));
        }
    }
    const warningBanners = [...document.querySelectorAll('.o_ar_banners .o_ar_banner.is-warning')];
    if (warningBanners.length !== 6) {
        throw new Error('expected six warning rows, got ' + warningBanners.length);
    }
    const order = [
        'no transaction code',
        'no country of origin',
        'no transport mode',
        'no VAT number recorded',
        'no weight configured',
        'no matching Intrastat code',
    ].map((needle) => rows.findIndex((text) => text.includes(needle)));
    if (order.some((idx) => idx < 0) || order.some((idx, i) => i && idx <= order[i - 1])) {
        throw new Error(
            'warning rows out of order: ' + JSON.stringify(order) + ' :: ' + rows.join(' | ')
        );
    }
    const infoBanner = banners()[banners().length - 1];
    if (!bannerText(infoBanner).includes('Unposted journal entries')) {
        throw new Error('unposted entries strip is not last: ' + bannerText(infoBanner));
    }
    if (infoBanner.classList.contains('is-warning')) {
        throw new Error('info strip marked as warning');
    }
    for (const banner of warningBanners) {
        if (!banner.querySelector('.o_ar_step_btn')) {
            throw new Error('dismiss control missing on: ' + bannerText(banner));
        }
    }
    if (findBanner('no transaction code').querySelector('.o_ar_banner_link')) {
        throw new Error('undefined transaction row must not offer an automatic fix');
    }
    for (const needle of [
        'no country of origin',
        'no transport mode',
        'no VAT number recorded',
    ]) {
        const banner = findBanner(needle);
        if (!banner.querySelector('.o_ar_banner_link')) {
            throw new Error('inline link missing on: ' + needle);
        }
        if (!banner.querySelector('.o_ar_step_btn')) {
            throw new Error('dismiss control missing on: ' + needle);
        }
    }
    // The report reads each line's own stored transaction code, never the company
    // default: the blank-line group row shows an empty Transaction cell while the
    // other Belgian line keeps its stored 11.
    const table = document.querySelector('.o_ar_table');
    if (!table) throw new Error('report table missing');
    const headCells = [...table.querySelectorAll('thead th')]
        .map((th) => (th.textContent || '').trim());
    const txCol = headCells.indexOf('Transaction');
    if (txCol < 0) throw new Error('Transaction column missing: ' + headCells.join(','));
    const cellText = (row, idx) => {
        const cells = [...row.querySelectorAll('td')];
        return cells[idx] ? (cells[idx].textContent || '').replace(/\s+/g, ' ').trim() : '';
    };
    const groupRows = [...table.querySelectorAll('tbody tr[data-line-id^="intrastat_group_"]')];
    if (!groupRows.length) throw new Error('no report group rows');
    const beRows = groupRows.filter((row) =>
        cellText(row, 0).startsWith('Dispatch - BE0477472701'));
    if (beRows.length !== 2) {
        throw new Error('expected two Belgian group rows, got ' + beRows.length);
    }
    const beTransactions = beRows.map((row) => cellText(row, txCol)).sort();
    if (JSON.stringify(beTransactions) !== JSON.stringify(['', '11'])) {
        throw new Error('unexpected Belgian Transaction cells: ' + JSON.stringify(beTransactions));
    }
    const otherRows = groupRows.filter((row) => !beRows.includes(row));
    if (otherRows.length !== 2) {
        throw new Error('expected two other group rows, got ' + otherRows.length);
    }
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""


@tagged("-standard", "intrastat_screens", "post_install", "-at_install")
class TestAccountIntrastatScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US"})
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields
        cls._prepare_data()

    @classmethod
    def _prepare_data(cls):
        env = cls.env
        country_be = env.ref("base.be")
        country_de = env.ref("base.de")
        country_nl = env.ref("base.nl")
        env.ref("base.EUR").active = True
        cls.company = env["res.company"].create(
            {
                "name": "Nordvik Intrastat ApS",
                "country_id": env.ref("base.dk").id,
                "currency_id": env.ref("base.EUR").id,
                "vat": "DK12345674",
                "city": "Aarhus",
                "zip": "8000",
                "phone": "+4512345678",
            }
        )
        cls.admin.write({"company_ids": [Command.link(cls.company.id)]})
        env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.company.write(
            {
                "account_fiscal_country_id": env.ref("base.dk").id,
                "currency_id": env.ref("base.EUR").id,
            }
        )
        cls.env = env(context={**env.context, "allowed_company_ids": [cls.company.id]})
        env = cls.env
        tx_code = env.ref("account_intrastat.intrastat_transaction_11")
        transport = env.ref("account_intrastat.intrastat_transport_3")
        cls.company.write(
            {
                "intrastat_default_invoice_transaction_code_id": tx_code.id,
                "intrastat_default_refund_transaction_code_id": tx_code.id,
            }
        )
        sale_journal = env["account.journal"].with_company(cls.company).search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        income = env["account.account"].with_company(cls.company).search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "income")],
            limit=1,
        )
        commodity = env.ref("account_intrastat.intrastat_commodity_85011010")
        extra_code = env["account.intrastat.code"].create(
            {
                "code": "99013200",
                "name": "Origin closing motor",
                "type": "commodity",
                "supplementary_unit": "p/st",
            }
        )
        cls.buyer_ok = env["res.partner"].create(
            {
                "name": "Belgian Buyer",
                "vat": "BE0477472701",
                "country_id": country_be.id,
                "company_id": cls.company.id,
            }
        )
        cls.buyer_no_vat = env["res.partner"].create(
            {
                "name": "Dutch Buyer Without VAT",
                "country_id": country_nl.id,
                "company_id": cls.company.id,
            }
        )
        cls.goods_ok = env["product.product"].with_company(cls.company).create(
            {
                "name": "Synchronous Motor 4.5kW",
                "company_id": cls.company.id,
                "list_price": 100.0,
                "standard_price": 50.0,
                "intrastat_code_id": commodity.id,
                "intrastat_supplementary_unit_amount": 1.0,
                "intrastat_origin_country_id": country_de.id,
                "weight": 2.0,
            }
        )
        cls.goods_no_origin = env["product.product"].with_company(cls.company).create(
            {
                "name": "Origin Closing Motor",
                "company_id": cls.company.id,
                "list_price": 80.0,
                "intrastat_code_id": extra_code.id,
                "intrastat_supplementary_unit_amount": 1.0,
                "weight": 1.0,
            }
        )
        cls.goods_no_weight = env["product.product"].with_company(cls.company).create(
            {
                "name": "Weightless Motor",
                "company_id": cls.company.id,
                "list_price": 60.0,
                "intrastat_code_id": commodity.id,
                "intrastat_origin_country_id": country_de.id,
                "weight": 0.0,
            }
        )
        cls.goods_no_code = env["product.product"].with_company(cls.company).create(
            {
                "name": "Unclassified Motor",
                "company_id": cls.company.id,
                "list_price": 40.0,
                "intrastat_origin_country_id": country_de.id,
                "weight": 1.0,
            }
        )
        today = fields.Date.context_today(env.user)
        cls.report_date = today

        def post_invoice(partner, lines, transport_mode=False):
            invoice = (
                env["account.move"]
                .with_company(cls.company)
                .create(
                    {
                        "company_id": cls.company.id,
                        "move_type": "out_invoice",
                        "journal_id": sale_journal.id,
                        "partner_id": partner.id,
                        "partner_shipping_id": partner.id,
                        "invoice_date": today,
                        "date": today,
                        "invoice_line_ids": [
                            Command.create(
                                {
                                    "product_id": product.id,
                                    "name": product.name,
                                    "quantity": qty,
                                    "price_unit": price,
                                    "account_id": income.id,
                                    "tax_ids": [Command.clear()],
                                }
                            )
                            for product, qty, price in lines
                        ],
                    }
                )
            )
            if transport_mode:
                invoice.intrastat_transport_mode_id = transport_mode.id
            invoice.action_post()
            return invoice

        post_invoice(
            cls.buyer_ok,
            [(cls.goods_ok, 5.0, 100.0)],
            transport_mode=transport,
        )
        post_invoice(
            cls.buyer_no_vat,
            [(cls.goods_no_origin, 2.0, 80.0), (cls.goods_no_weight, 1.0, 60.0)],
        )
        post_invoice(cls.buyer_ok, [(cls.goods_no_code, 1.0, 40.0)])
        # Flush the invoices above so their stored transaction code is the configured default.
        env.flush_all()
        # A qualifying line whose own stored transaction code is blank: post it while the
        # company default is clear, flush so the stored line code stays blank, then restore
        # the default so the report is generated with a company default configured; the
        # blank line must stay blank and still raise the undefined-transaction warning.
        cls.company.intrastat_default_invoice_transaction_code_id = False
        cls.missing_transaction_invoice = post_invoice(
            cls.buyer_ok,
            [(cls.goods_ok, 1.0, 100.0)],
            transport_mode=transport,
        )
        env.flush_all()
        cls.company.intrastat_default_invoice_transaction_code_id = tx_code.id
        draft = (
            env["account.move"]
            .with_company(cls.company)
            .create(
                {
                    "company_id": cls.company.id,
                    "move_type": "out_invoice",
                    "journal_id": sale_journal.id,
                    "partner_id": cls.buyer_ok.id,
                    "partner_shipping_id": cls.buyer_ok.id,
                    "invoice_date": today,
                    "date": today,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": cls.goods_ok.id,
                                "name": cls.goods_ok.name,
                                "quantity": 1.0,
                                "price_unit": 100.0,
                                "account_id": income.id,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        cls.draft_invoice = draft
        env.flush_all()

    def _shoot(self, filename, ready_js, scheme="light", viewport="desktop"):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        settings = self.env["res.users.settings"]._find_or_create_for_user(self.admin)
        settings.color_scheme = scheme
        old_size = self.browser_size
        self.browser_size = "390x844" if viewport == "mobile" else "1600x900"
        original = ChromeBrowser._handle_console

        def handle(browser, type=None, args=None, **kw):  # noqa: A002 - browser API name
            text = str(browser._from_remoteobject(args[0])) if args else ""
            if text.startswith(MARK):
                target = folder / text[len(MARK):].strip()
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                def save(done, target=target):
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        code = (
            SHOT_JS.replace("__WAIT_FOR__", WAIT_FOR + ready_js)
            .replace("__MARK__", json.dumps(MARK + filename))
        )
        try:
            with mock.patch.object(ChromeBrowser, "_handle_console", handle):
                self.browser_js(
                    REPORT_URL,
                    code,
                    login="admin",
                    cookies={"cids": str(self.company.id), "color_scheme": scheme},
                    timeout=120,
                )
        finally:
            self.browser_size = old_size
        self.assertTrue((folder / filename).exists(), filename)

    def test_A3_warning_stack_banners_and_links(self):
        """A3 UI: warning stack rows, inline links and drill-down lists in a real browser."""
        code = CHECK_WARNINGS_JS.replace("__WAIT_FOR__", WAIT_FOR)
        self.browser_js(
            REPORT_URL,
            code,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # Origin drill-down: affected invoice lines with the origin-country column.
        click_setup = "(async () => {\n" + WAIT_FOR + """
await until(() => banners().length >= 7, 'banners');
const origin = findBanner('no country of origin');
origin.querySelector('.o_ar_banner_link').click();
await until(() => document.querySelector('.o_list_view .o_data_row'), 'origin list view');
const headers = [...document.querySelectorAll('.o_list_view thead th')]
    .map((th) => (th.textContent || '').trim());
if (!headers.includes('Origin Country')) {
    throw new Error('origin column missing: ' + headers.join(','));
}
const originRows = document.querySelectorAll('.o_list_view .o_data_row');
if (originRows.length !== 1) throw new Error('expected one origin row, got ' + originRows.length);
if (!(originRows[0].textContent || '').includes('Origin Closing Motor')) {
    throw new Error('unexpected origin row');
}
console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""
        self.browser_js(
            REPORT_URL,
            click_setup,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # Transport drill-down: affected moves with the transport-mode column.
        transport_js = "(async () => {\n" + WAIT_FOR + """
await until(() => banners().length >= 7, 'banners');
const transport = findBanner('no transport mode');
transport.querySelector('.o_ar_banner_link').click();
await until(() => document.querySelector('.o_list_view .o_data_row'), 'transport list view');
const headers = [...document.querySelectorAll('.o_list_view thead th')]
    .map((th) => (th.textContent || '').trim());
if (!headers.includes('Transport Mode')) {
    throw new Error('transport column missing: ' + headers.join(','));
}
const rows = [...document.querySelectorAll('.o_list_view .o_data_row')];
if (rows.length !== 2) throw new Error('expected two moves without transport, got ' + rows.length);
console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""
        self.browser_js(
            REPORT_URL,
            transport_js,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # VAT drill-down: affected partner list only.
        vat_js = "(async () => {\n" + WAIT_FOR + """
await until(() => banners().length >= 7, 'banners');
const vat = findBanner('no VAT number recorded');
vat.querySelector('.o_ar_banner_link').click();
await until(() => document.querySelector('.o_list_view .o_data_row'), 'partner list view');
const rows = [...document.querySelectorAll('.o_list_view .o_data_row')];
if (rows.length !== 1) throw new Error('expected one partner without VAT, got ' + rows.length);
if (!(rows[0].textContent || '').includes('Dutch Buyer Without VAT')) {
    throw new Error('unexpected partner row');
}
console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""
        self.browser_js(
            REPORT_URL,
            vat_js,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_S1_warning_stack_screenshots(self):
        ready = """
await until(() => banners().length >= 7, 'warning stack');
const warningRows = [...document.querySelectorAll('.o_ar_banners .o_ar_banner.is-warning')]
    .map(bannerText);
if (warningRows.length !== 6) throw new Error('expected six warning rows');
const order = [
    'no transaction code',
    'no country of origin',
    'no transport mode',
    'no VAT number recorded',
    'no weight configured',
    'no matching Intrastat code',
].map((needle) => warningRows.findIndex((text) => text.includes(needle)));
if (order.some((idx) => idx < 0) || order.some((idx, i) => i && idx <= order[i - 1])) {
    throw new Error('warning rows out of order: ' + JSON.stringify(order));
}
const infoBanner = banners()[banners().length - 1];
if (!bannerText(infoBanner).includes('Unposted journal entries')) {
    throw new Error('unposted entries strip is not last');
}
"""
        self._shoot("intrastat_warnings.png", ready, scheme="light", viewport="desktop")
        self._shoot("intrastat_warnings.mobile.png", ready, scheme="light", viewport="mobile")
        if self.has_theme:
            self._shoot("intrastat_warnings.dark.png", ready, scheme="dark", viewport="desktop")
