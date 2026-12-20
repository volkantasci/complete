# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
import html
import json
import re
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged

RES_PARTNER_MODEL = "res.partner"

WAIT_HELPER_JS = """
const waitFor = (fn, label, ms = 20000) =>
    new Promise((resolve, reject) => {
        const start = Date.now();
        const tick = () => {
            const res = fn();
            if (res) return resolve(res);
            if (Date.now() - start > ms) {
                return reject(new Error("Timeout waiting for " + label));
            }
            setTimeout(tick, 120);
        };
        tick();
    });
"""


@tagged("post_install", "-at_install")
class EquityPortalCase(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")

    def _company_partner(self, name, email=None):
        values = {
            "name": name,
            "is_company": True,
            "vat": "EQ" + str(sum(ord(char) for char in name)),
            "company_id": self.env.company.id,
            "equity_currency_id": self.usd.id,
        }
        if email:
            values["email"] = email
        return self.env["res.partner"].create(values)

    def _holder(self, name, email=None):
        values = {"name": name, "is_company": False}
        if email:
            values["email"] = email
        return self.env["res.partner"].create(values)

    def _seed_portal_equity(self, company_name="Portal Equity Co"):
        today = fields.Date.context_today(self.env.user)
        company = self._company_partner(company_name, email="portal.company@example.com")
        common = self.env["equity.security.class"].create(
            {"name": "Portal Common Shares", "class_type": "shares"}
        )
        clara = self._holder("Portal Clara", email="portal.clara@example.com")
        kenji = self._holder("Portal Kenji", email="portal.kenji@example.com")
        outsider = self._holder("Portal Outsider", email="portal.outsider@example.com")
        issuance = self.env["equity.transaction"].create(
            {
                "partner_id": company.id,
                "transaction_type": "issuance",
                "date": today - timedelta(days=20),
                "security_class_id": common.id,
                "securities": 1000,
                "security_price": 10.0,
                "subscriber_id": clara.id,
            }
        )
        transfer = self.env["equity.transaction"].create(
            {
                "partner_id": company.id,
                "transaction_type": "transfer",
                "date": today - timedelta(days=10),
                "security_class_id": common.id,
                "securities": 200,
                "security_price": 15.0,
                "seller_id": clara.id,
                "subscriber_id": kenji.id,
            }
        )
        valuation = self.env["equity.valuation"].create(
            {
                "partner_id": company.id,
                "date": today,
                "valuation": 100000.0,
            }
        )
        return {
            "today": today,
            "company": company,
            "common": common,
            "clara": clara,
            "kenji": kenji,
            "outsider": outsider,
            "issuance": issuance,
            "transfer": transfer,
            "valuation": valuation,
        }

    def test_scenario_a3_portal_equity_shareholder_pages(self):
        data = self._seed_portal_equity()
        company = data["company"]
        new_test_user(
            self.env,
            login="equity_portal_http",
            password="equity_portal_http",
            groups="base.group_portal",
            partner_id=data["clara"].id,
        )
        outsider_user = new_test_user(
            self.env,
            login="equity_portal_outsider",
            password="equity_portal_outsider",
            groups="base.group_portal",
            partner_id=data["outsider"].id,
        )
        self.authenticate("equity_portal_http", "equity_portal_http")
        response = self.url_open("/my/equity")
        self.assertEqual(response.status_code, 200)
        self.assertIn(company.name, response.text)
        self.assertIn("Ownership", response.text)

        detail = self.url_open(f"/my/equity/{company.id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(company.name, detail.text)
        self.assertIn("Transaction History", detail.text)
        self.assertIn("80.00%", detail.text)
        self.assertIn("800.00", detail.text)
        self.assertIn("equity.ValuationChart", detail.text)

        self.authenticate("equity_portal_outsider", "equity_portal_outsider")
        denied = self.url_open(f"/my/equity/{company.id}", allow_redirects=False)
        self.assertEqual(denied.status_code, 404)
        # Touch the variable so linters see it used in the setup.
        self.assertTrue(outsider_user)

    def test_scenario_a3_portal_equity_tokenized_links(self):
        data = self._seed_portal_equity(company_name="Token Equity Co")
        company = data["company"]
        token = data["clara"]._equity_ensure_token()
        detail = self.url_open(
            f"/my/equity/{company.id}?access_token={token}", allow_redirects=False
        )
        self.assertEqual(detail.status_code, 200)
        self.assertIn(company.name, detail.text)
        self.assertIn("80.00%", detail.text)

        listing = self.url_open(f"/my/equity?access_token={token}", allow_redirects=False)
        self.assertEqual(listing.status_code, 200)
        self.assertIn(company.name, listing.text)

        invalid = self.url_open(
            f"/my/equity/{company.id}?access_token=not-a-valid-token",
            allow_redirects=False,
        )
        self.assertEqual(invalid.status_code, 404)
        invalid_list = self.url_open(
            "/my/equity?access_token=not-a-valid-token", allow_redirects=False
        )
        self.assertEqual(invalid_list.status_code, 404)
        login_redirect = self.url_open("/my/equity", allow_redirects=False)
        self.assertIn(login_redirect.status_code, (301, 302, 303))
        self.assertIn("/web/login", login_redirect.headers.get("Location", ""))

    def test_scenario_a3_portal_valuation_curve_uses_historical_cap_table(self):
        today = fields.Date.context_today(self.env.user)
        company = self._company_partner("Curve Equity Co", email="curve.company@example.com")
        common = self.env["equity.security.class"].create(
            {"name": "Curve Common Shares", "class_type": "shares"}
        )
        clara = self._holder("Curve Clara", email="curve.clara@example.com")
        self.env["equity.transaction"].create(
            {
                "partner_id": company.id,
                "transaction_type": "issuance",
                "date": today - relativedelta(months=12),
                "security_class_id": common.id,
                "securities": 1000,
                "security_price": 10.0,
                "subscriber_id": clara.id,
            }
        )
        for offset, amount in ((11, 50000.0), (5, 100000.0), (0, 200000.0)):
            self.env["equity.valuation"].create(
                {
                    "partner_id": company.id,
                    "date": today - relativedelta(months=offset),
                    "valuation": amount,
                }
            )
        token = clara._equity_ensure_token()
        detail = self.url_open(
            f"/my/equity/{company.id}?access_token={token}", allow_redirects=False
        )
        self.assertEqual(detail.status_code, 200)
        match = re.search(
            r'<owl-component[^>]*name="equity\.ValuationChart"[^>]*props="([^"]*)"',
            detail.text,
        )
        self.assertTrue(match, "Valuation chart payload was not rendered")
        props = json.loads(html.unescape(match.group(1)))
        your_values = [round(value, 2) for value in props["chart"]["yourValues"]]
        total_values = [round(value, 2) for value in props["chart"]["totalValues"]]
        self.assertEqual(len(your_values), 12)
        self.assertEqual(your_values, [50000.0] * 6 + [100000.0] * 5 + [200000.0])
        self.assertEqual(total_values, your_values)

    def test_scenario_a3_portal_ubo_submission_and_confirmation(self):
        today = fields.Date.context_today(self.env.user)
        company = self._company_partner("Portal UBO Co", email="portal.ubo@example.com")
        company.write(
            {
                "equity_legal_form": "Public Benefit Corporation",
                "equity_formation_date": date(2020, 6, 1),
            }
        )
        holder1 = self._holder("Portal UBO Holder", email="portal.ubo.holder@example.com")
        existing_ubo = self.env["equity.ubo"].create(
            {
                "partner_id": company.id,
                "holder_id": holder1.id,
                "control_method": "co_1",
                "ownership": 40.0,
                "voting_rights": 40.0,
                "start_date": today - timedelta(days=100),
            }
        )
        company.action_partner_ubo_send()
        token = company.sudo().equity_access_token
        self.assertTrue(token)

        page = self.url_open(
            f"/my/ubo?partner_id={company.id}&access_token={token}",
            allow_redirects=False,
        )
        self.assertEqual(page.status_code, 200)
        self.assertIn(company.name, page.text)
        self.assertIn("Beneficial ownership disclosure form", page.text)
        page_token_only = self.url_open(
            f"/my/ubo?access_token={token}", allow_redirects=False
        )
        self.assertEqual(page_token_only.status_code, 200)
        invalid = self.url_open(
            f"/my/ubo?partner_id={company.id}&access_token=invalid-token",
            allow_redirects=False,
        )
        self.assertEqual(invalid.status_code, 404)

        attachment_data = base64.b64encode(b"identity-document-bytes").decode()
        result = self.make_jsonrpc_request(
            "/my/ubo/submit/data",
            {
                "partner_id": company.id,
                "access_token": token,
                "data": {
                    "representative_name": "Portal Representative",
                    "representative_position": "Managing Director",
                    "holders": [
                        {
                            "id": existing_ubo.id,
                            "control_method": "co_1",
                            "ownership": 60.0,
                            "voting_rights": 60.0,
                            "start_date": today.isoformat(),
                            "end_date": False,
                        },
                        {
                            "name": "Portal New Owner",
                            "email": "portal.new.owner@example.com",
                            "birth_date": "1985-05-06",
                            "birth_place": "Ankara",
                            "national_identifier": "P-123",
                            "pep": True,
                            "control_method": "co_1",
                            "ownership": 40.0,
                            "voting_rights": 40.0,
                            "start_date": today.isoformat(),
                            "attachments": [
                                {
                                    "name": "id-card.txt",
                                    "datas": attachment_data,
                                    "mimetype": "text/plain",
                                }
                            ],
                        },
                    ],
                },
            },
        )
        self.assertTrue(result.get("success"))
        self.assertIn("/my/ubo/submit", result["redirect_url"])
        existing_ubo.invalidate_recordset()
        self.assertAlmostEqual(existing_ubo.ownership, 60.0)
        self.assertAlmostEqual(existing_ubo.voting_rights, 60.0)
        new_holder = self.env["res.partner"].search(
            [("email", "=", "portal.new.owner@example.com")], limit=1
        )
        self.assertTrue(new_holder)
        self.assertEqual(new_holder.birth_date, date(1985, 5, 6))
        self.assertTrue(new_holder.ubo_pep)
        new_ubo = self.env["equity.ubo"].search(
            [("partner_id", "=", company.id), ("holder_id", "=", new_holder.id)]
        )
        self.assertEqual(len(new_ubo), 1)
        self.assertEqual(len(new_ubo.attachment_ids), 1)
        self.assertEqual(new_ubo.attachment_ids.name, "id-card.txt")
        report_attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", RES_PARTNER_MODEL),
                ("res_id", "=", company.id),
                ("name", "=", "UBO_report.pdf"),
            ]
        )
        self.assertEqual(len(report_attachment), 1)
        self.assertEqual(report_attachment.mimetype, "application/pdf")
        report_bytes = report_attachment.raw.content
        self.assertTrue(report_bytes.startswith(b"%PDF"))
        activity_type = self.env.ref("equity.equity_ubo_form_mail_activity")
        self.assertEqual(
            self.env["mail.activity"].search_count(
                [
                    ("res_model", "=", RES_PARTNER_MODEL),
                    ("res_id", "=", company.id),
                    ("activity_type_id", "=", activity_type.id),
                ]
            ),
            0,
        )

        closed = self.url_open(
            f"/my/ubo?partner_id={company.id}&access_token={token}",
            allow_redirects=False,
        )
        self.assertIn(closed.status_code, (301, 302, 303))
        location = closed.headers.get("Location", "")
        self.assertIn("/my/ubo/submit", location)
        confirmation = self.url_open(location)
        self.assertEqual(confirmation.status_code, 200)
        self.assertIn("Beneficial ownership form submitted", confirmation.text)
        invalid_confirmation = self.url_open(
            f"/my/ubo/submit?partner_id={company.id}&access_token=invalid-token",
            allow_redirects=False,
        )
        self.assertEqual(invalid_confirmation.status_code, 404)

    def test_scenario_a3_ubo_report_html_and_pdf(self):
        company = self._company_partner("Report UBO Co", email="report.ubo@example.com")
        company.write(
            {
                "equity_legal_form": "Limited Liability Company",
                "equity_formation_date": date(2019, 1, 2),
            }
        )
        holder = self._holder("Report Holder", email="report.holder@example.com")
        self.env["equity.ubo"].create(
            {
                "partner_id": company.id,
                "holder_id": holder.id,
                "control_method": "co_1",
                "ownership": 25.0,
                "voting_rights": 30.0,
            }
        )
        report = self.env["ir.actions.report"]
        html, _kind = report._render_qweb_html(
            "equity.action_equity_ubo_report",
            [company.id],
            data={
                "representative_name": "Report Representative",
                "representative_position": "Chairman",
            },
        )
        html_text = html.decode("utf-8")
        self.assertIn("Ultimate Beneficial Owner Report", html_text)
        self.assertIn("Limited Liability Company", html_text)
        self.assertIn("Report Holder", html_text)
        self.assertIn("Report Representative", html_text)
        self.assertIn("Company - Category 1", html_text)
        pdf_bytes, pdf_type = (
            report.with_context(force_report_rendering=True)._render_qweb_pdf(
                "equity.action_equity_ubo_report",
                [company.id],
                data={
                    "representative_name": "Report Representative",
                    "representative_position": "Chairman",
                },
            )
        )
        self.assertEqual(pdf_type, "pdf")
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_scenario_a12_portal_owl_pages_render(self):
        data = self._seed_portal_equity(company_name="Browser Equity Co")
        company = data["company"]
        token = data["clara"]._equity_ensure_token()
        js = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(() => document.querySelector(".o_equity_kpi_card"), "KPI cards");
            await waitFor(
                () => document.querySelector(".o_equity_chart_card canvas"),
                "Valuation chart"
            );
            await waitFor(
                () => document.querySelectorAll(".o_equity_ledger_table tbody tr").length >= 1,
                "Ledger rows"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(
            f"/my/equity/{company.id}?access_token={token}",
            js,
            login=None,
            timeout=90,
        )

        ubo_company = self._company_partner("Browser UBO Co", email="browser.ubo@example.com")
        holder = self._holder("Browser UBO Holder", email="browser.holder@example.com")
        self.env["equity.ubo"].create(
            {
                "partner_id": ubo_company.id,
                "holder_id": holder.id,
                "control_method": "co_1",
                "ownership": 50.0,
            }
        )
        ubo_company.action_partner_ubo_send()
        ubo_token = ubo_company.sudo().equity_access_token
        ubo_js = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(() => document.querySelector(".o_equity_ubo_form"), "UBO form");
            await waitFor(
                () => document.querySelectorAll(".o_equity_ubo_holder").length >= 1,
                "UBO holder cards"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(
            f"/my/ubo?partner_id={ubo_company.id}&access_token={ubo_token}",
            ubo_js,
            login=None,
            timeout=90,
        )

    def test_scenario_a12_backend_cap_table_action_renders(self):
        data = self._seed_portal_equity(company_name="Browser Cap Table Co")
        action = self.env.ref("equity.action_equity_cap_table")
        js = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(() => document.querySelector(".o_equity_cap_table"), "Cap table");
            await waitFor(
                () => document.querySelector(".o_equity_holder_row"),
                "Holder rows"
            );
            await waitFor(
                () => document.querySelector(".o_equity_cell_link"),
                "Drill-down cell"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(
            f"/odoo/action-{action.id}",
            js,
            login="admin",
            timeout=90,
        )
        js_new = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () => document.querySelector(".o_equity_new_transaction"),
                "New transaction button"
            );
            document.querySelector(".o_equity_new_transaction").click();
            await waitFor(() => document.querySelector(".o_form_view"), "New transaction form");
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(
            f"/odoo/action-{action.id}",
            js_new,
            login="admin",
            timeout=90,
        )
        js_drill = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(() => document.querySelector(".o_equity_cell_link"), "Drill-down cell");
            document.querySelector(".o_equity_cell_link").click();
            await waitFor(
                () => document.querySelector(".o_list_view .o_data_row"),
                "Filtered transaction list"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(
            f"/odoo/action-{action.id}",
            js_drill,
            login="admin",
            timeout=90,
        )
        self.assertTrue(data["company"].exists())
