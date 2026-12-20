# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
import json
from contextlib import contextmanager as _contextlib_manager
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from odoo import Command, fields
from odoo import tests as _equity_tests
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import mute_logger
from psycopg2 import IntegrityError

RES_PARTNER_MODEL = "res.partner"


class EquityBackendCase(_equity_tests.TransactionCase):
    @_contextlib_manager
    def _expect_failure_and_rollback(self, exception_type):
        assertion = self.assertRaises(exception_type)
        with assertion:
            yield

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.active = True

    def _company_partner(self, name, company=None, currency=None, email=None):
        company = company or self.env.company
        values = {
            "name": name,
            "is_company": True,
            "vat": "EQ" + str(sum(ord(char) for char in name)),
            "company_id": company.id,
            "equity_currency_id": (currency or company.currency_id or self.usd).id,
        }
        if email:
            values["email"] = email
        return self.env["res.partner"].create(values)

    def _holder(self, name, email=None, is_company=False, company=None):
        values = {"name": name, "is_company": is_company}
        if is_company:
            values["vat"] = "EQ" + str(sum(ord(char) for char in name))
        if email:
            values["email"] = email
        if company:
            values["company_id"] = company.id
        return self.env["res.partner"].create(values)

    def _classes(self):
        common = self.env["equity.security.class"].create(
            {"name": "Common Shares", "class_type": "shares", "sequence": 10}
        )
        common.write({"share_votes": 1, "dividend_payout": True})
        preferred = self.env["equity.security.class"].create(
            {"name": "Series A Preferred", "class_type": "shares", "sequence": 20}
        )
        preferred.write({"share_votes": 2, "dividend_payout": True})
        options = self.env["equity.security.class"].create(
            {"name": "Employee Options", "class_type": "options", "sequence": 30}
        )
        options.write({"share_votes": 0, "dividend_payout": False})
        return common, preferred, options

    def _transaction(self, company, holder, security_class, securities, **extra):
        values = {
            "partner_id": company.id,
            "transaction_type": "issuance",
            "date": fields.Date.context_today(self.env.user) - timedelta(days=20),
            "subscriber_id": holder.id if holder else False,
            "security_class_id": security_class.id,
            "securities": securities,
            "security_price": 10.0,
        }
        values.update(extra)
        return self.env["equity.transaction"].create(values)

    def _seed_company(self, name="Equity Issuer", company=None, currency=None):
        today = fields.Date.context_today(self.env.user)
        company_partner = self._company_partner(name, company=company, currency=currency)
        common, preferred, options = self._classes()
        clara = self._holder("Clara Lindholm", email="clara@example.com")
        nadia = self._holder("Nadia Okafor", email="nadia@example.com")
        kenji = self._holder("Kenji Takahashi", email="kenji@example.com")
        horizon = self._holder("Horizon Seed Fund LP", email="horizon@example.com", is_company=True)

        issuance_clara = self._transaction(
            company_partner,
            clara,
            common,
            1000,
            date=today - timedelta(days=300),
            security_price=10.0,
        )
        issuance_horizon = self._transaction(
            company_partner,
            horizon,
            preferred,
            500,
            date=today - timedelta(days=250),
            security_price=20.0,
        )
        issuance_nadia = self._transaction(
            company_partner,
            nadia,
            options,
            200,
            date=today - timedelta(days=200),
            security_price=5.0,
        )
        issuance_pool = self._transaction(
            company_partner,
            None,
            options,
            100,
            date=today - timedelta(days=180),
            security_price=5.0,
        )
        transfer = self.env["equity.transaction"].create(
            {
                "partner_id": company_partner.id,
                "transaction_type": "transfer",
                "date": today - timedelta(days=150),
                "security_class_id": common.id,
                "securities": 200,
                "security_price": 15.0,
                "seller_id": clara.id,
                "subscriber_id": kenji.id,
            }
        )
        exercise = self.env["equity.transaction"].create(
            {
                "partner_id": company_partner.id,
                "transaction_type": "exercise",
                "date": today - timedelta(days=100),
                "security_class_id": options.id,
                "destination_class_id": common.id,
                "securities": 100,
                "security_price": 12.0,
                "subscriber_id": nadia.id,
            }
        )
        cancellation = self.env["equity.transaction"].create(
            {
                "partner_id": company_partner.id,
                "transaction_type": "cancellation",
                "date": today - timedelta(days=50),
                "security_class_id": common.id,
                "securities": 50,
                "security_price": 15.0,
                "subscriber_id": kenji.id,
            }
        )
        valuation = self.env["equity.valuation"].create(
            {
                "partner_id": company_partner.id,
                "date": today - timedelta(days=10),
                "event": "audit",
                "valuation": 100000.0,
            }
        )
        return {
            "today": today,
            "company": company_partner,
            "common": common,
            "preferred": preferred,
            "options": options,
            "clara": clara,
            "nadia": nadia,
            "kenji": kenji,
            "horizon": horizon,
            "transactions": {
                "clara": issuance_clara,
                "horizon": issuance_horizon,
                "nadia": issuance_nadia,
                "pool": issuance_pool,
                "transfer": transfer,
                "exercise": exercise,
                "cancellation": cancellation,
            },
            "valuation": valuation,
        }


@_equity_tests.tagged("post_install", "-at_install")
class TestEquityCapTableAndValuation(EquityBackendCase):
    def test_scenario_a2_cap_table_live_sql_and_metrics(self):
        data = self._seed_company()
        company = data["company"]
        rows = self.env["equity.cap.table"].search([("partner_id", "=", company.id)])
        by_key = {
            (row.holder_id.id or False, row.security_class_id.id): row for row in rows
        }

        clara_common = by_key[(data["clara"].id, data["common"].id)]
        kenji_common = by_key[(data["kenji"].id, data["common"].id)]
        nadia_common = by_key[(data["nadia"].id, data["common"].id)]
        nadia_options = by_key[(data["nadia"].id, data["options"].id)]
        horizon_pref = by_key[(data["horizon"].id, data["preferred"].id)]
        pool_options = by_key[(False, data["options"].id)]

        self.assertAlmostEqual(clara_common.securities, 800.0)
        self.assertAlmostEqual(kenji_common.securities, 150.0)
        self.assertAlmostEqual(nadia_common.securities, 100.0)
        self.assertAlmostEqual(nadia_options.securities, 100.0)
        self.assertAlmostEqual(horizon_pref.securities, 500.0)
        self.assertAlmostEqual(pool_options.securities, 100.0)

        self.assertAlmostEqual(clara_common.votes, 800.0)
        self.assertAlmostEqual(horizon_pref.votes, 1000.0)
        self.assertAlmostEqual(nadia_options.votes, 0.0)

        self.assertAlmostEqual(clara_common.ownership, 800.0 / 1550.0 * 100.0, places=4)
        self.assertAlmostEqual(
            clara_common.voting_rights, 800.0 / 2050.0 * 100.0, places=4
        )
        self.assertAlmostEqual(
            clara_common.dividend_payout, 800.0 / 1550.0 * 100.0, places=4
        )
        self.assertAlmostEqual(
            clara_common.dilution, 800.0 / 1750.0 * 100.0, places=4
        )
        self.assertAlmostEqual(
            clara_common.valuation, 800.0 / 1750.0 * 100000.0, places=2
        )
        self.assertAlmostEqual(
            horizon_pref.voting_rights, 1000.0 / 2050.0 * 100.0, places=4
        )
        self.assertAlmostEqual(pool_options.ownership, 0.0)
        self.assertAlmostEqual(pool_options.voting_rights, 0.0)
        self.assertAlmostEqual(pool_options.dividend_payout, 0.0)
        self.assertAlmostEqual(pool_options.dilution, 100.0 / 1750.0 * 100.0, places=4)
        self.assertAlmostEqual(
            nadia_options.ownership, 0.0
        )

        cap_data = self.env["equity.cap.table"].get_cap_table_data([company.id])[
            company.id
        ]
        holders = {holder["holder_id"]: holder for holder in cap_data["holders"]}
        self.assertAlmostEqual(holders[data["clara"].id]["securities"], 800.0)
        self.assertAlmostEqual(
            holders[data["clara"].id]["dilution"], 800.0 / 1750.0 * 100.0, places=4
        )
        self.assertAlmostEqual(holders[data["nadia"].id]["securities"], 200.0)
        self.assertAlmostEqual(
            holders[data["nadia"].id]["dilution"], 200.0 / 1750.0 * 100.0, places=4
        )
        self.assertIn(False, holders)
        self.assertEqual(cap_data["totals"]["securities"], 1750.0)
        self.assertAlmostEqual(cap_data["totals"]["ownership"], 100.0, places=4)
        self.assertAlmostEqual(cap_data["totals"]["voting_rights"], 100.0, places=4)
        self.assertAlmostEqual(cap_data["totals"]["dilution"], 100.0, places=4)
        self.assertAlmostEqual(cap_data["totals"]["valuation"], 100000.0, places=2)
        self.assertAlmostEqual(cap_data["latest_valuation"], 100000.0)
        self.assertAlmostEqual(
            cap_data["totals"]["securities_by_class"][str(data["common"].id)], 1050.0
        )

        securities_per_class = self.env["equity.security.class"]._get_securities_per_class()
        self.assertAlmostEqual(securities_per_class[data["common"].id], 1050.0)
        self.assertAlmostEqual(securities_per_class[data["preferred"].id], 500.0)
        self.assertAlmostEqual(securities_per_class[data["options"].id], 200.0)
        class_data = data["common"]._get_cap_table_data()
        self.assertTrue(class_data)
        self.assertAlmostEqual(sum(item["securities"] for item in class_data), 1050.0)

    def test_scenario_a2_transaction_constraints_and_currency_lock(self):
        today = fields.Date.context_today(self.env.user)
        company = self._company_partner("Constraint Company", currency=self.usd)
        clara = self._holder("Constraint Clara", email="constraint.clara@example.com")
        bob = self._holder("Constraint Bob", email="constraint.bob@example.com")
        common = self.env["equity.security.class"].create(
            {"name": "Constraint Common", "class_type": "shares"}
        )
        options = self.env["equity.security.class"].create(
            {"name": "Constraint Options", "class_type": "options"}
        )
        self._transaction(company, clara, common, 100)
        pool_tx = self._transaction(company, None, options, 50)
        self.assertTrue(pool_tx)

        def new_values(**overrides):
            vals = {
                "partner_id": company.id,
                "transaction_type": "issuance",
                "date": today,
                "subscriber_id": clara.id,
                "security_class_id": common.id,
                "securities": 10,
                "security_price": 1.0,
            }
            vals.update(overrides)
            return vals

        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(new_values(securities=0))
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(new_values(securities=-5))
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(subscriber_id=False)
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="transfer",
                    seller_id=clara.id,
                    subscriber_id=clara.id,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(seller_id=bob.id)
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(destination_class_id=common.id)
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="exercise",
                    subscriber_id=clara.id,
                    security_class_id=common.id,
                    destination_class_id=common.id,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="exercise",
                    subscriber_id=clara.id,
                    security_class_id=options.id,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="exercise",
                    subscriber_id=clara.id,
                    security_class_id=options.id,
                    destination_class_id=options.id,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="transfer",
                    seller_id=clara.id,
                    subscriber_id=bob.id,
                    securities=500,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="cancellation",
                    subscriber_id=clara.id,
                    securities=500,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(
                    transaction_type="transfer",
                    seller_id=clara.id,
                    subscriber_id=bob.id,
                    securities=100,
                    equity_currency_id=self.eur.id,
                )
            )
        with self._expect_failure_and_rollback(ValidationError):
            common.write({"class_type": "options"})
        with self._expect_failure_and_rollback(ValidationError):
            second_tx = self._transaction(company, bob, common, 5)
            second_tx.write({"equity_currency_id": self.eur.id})

        other_company = self.env["res.company"].create(
            {"name": "Constraint Scope Company B"}
        )
        outsider = self.env["res.partner"].create(
            {
                "name": "Constraint Outsider",
                "company_id": other_company.id,
            }
        )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.transaction"].create(
                new_values(subscriber_id=outsider.id)
            )

    def test_scenario_a2_option_expiration_and_valuation_math(self):
        today = fields.Date.context_today(self.env.user)
        company = self._company_partner("Valuation Company", currency=self.usd)
        clara = self._holder("Valuation Clara", email="valuation.clara@example.com")
        nadia = self._holder("Valuation Nadia", email="valuation.nadia@example.com")
        common = self.env["equity.security.class"].create(
            {"name": "Valuation Common", "class_type": "shares"}
        )
        options = self.env["equity.security.class"].create(
            {"name": "Valuation Options", "class_type": "options"}
        )
        self._transaction(company, clara, common, 1000, date=today, security_price=10.0)
        option_tx = self._transaction(
            company, nadia, options, 200, date=today, security_price=5.0
        )
        self.assertEqual(option_tx.expiration_date, today + relativedelta(years=3))
        self.assertIn("remaining", option_tx.expiration_diff)
        self.assertIn("3", option_tx.expiration_diff)

        expired_company = self._company_partner("Expired Options Company", currency=self.usd)
        expired_tx = self._transaction(
            expired_company,
            None,
            options,
            10,
            date=today - timedelta(days=365 * 4),
            security_price=1.0,
        )
        self.assertEqual(expired_tx.expiration_diff, "Expired")

        valuation = self.env["equity.valuation"].create(
            {
                "partner_id": company.id,
                "date": today,
                "valuation": 120000.0,
            }
        )
        self.assertAlmostEqual(valuation.securities, 1200.0)
        self.assertAlmostEqual(valuation.shares, 1000.0)
        self.assertAlmostEqual(valuation.security_price, 100.0)
        self.assertAlmostEqual(valuation.share_price, 120.0)
        valuation.write({"share_price": 150.0})
        self.assertAlmostEqual(valuation.valuation, 150000.0)
        self.assertAlmostEqual(valuation.share_price, 150.0)
        self.assertAlmostEqual(valuation.security_price, 125.0)

        empty_company = self._company_partner("Empty Valuation Company", currency=self.usd)
        empty_valuation = self.env["equity.valuation"].create(
            {
                "partner_id": empty_company.id,
                "date": today,
                "valuation": 5000.0,
            }
        )
        self.assertAlmostEqual(empty_valuation.securities, 0.0)
        self.assertAlmostEqual(empty_valuation.shares, 0.0)
        self.assertAlmostEqual(empty_valuation.security_price, 0.0)
        self.assertAlmostEqual(empty_valuation.share_price, 0.0)

    def test_scenario_a2_transaction_display_name(self):
        data = self._seed_company()
        issuance = data["transactions"]["clara"]
        self.assertEqual(
            issuance.display_name, "Issuance 1000.00 Common Shares"
        )
        self.assertNotIn(issuance._name, issuance.display_name)
        option_issuance = data["transactions"]["nadia"]
        self.assertEqual(
            option_issuance.display_name,
            "Issuance 200.00 Employee Options",
        )

    def test_scenario_a2_partner_fields_dashboard_and_actions(self):
        data = self._seed_company()
        company = data["company"]
        self.assertEqual(company.equity_transaction_count, 7)
        self.assertEqual(company.equity_shareholders_count, 4)
        self.assertIn("100.0K", company.equity_last_valuation)
        graph = json.loads(company.equity_kanban_dashboard_graph)
        self.assertEqual(len(graph), 1)
        self.assertFalse(graph[0]["is_sample_data"])
        self.assertEqual(len(graph[0]["values"]), 12)

        empty_company = self._company_partner("No Equity Company", currency=self.usd)
        self.assertEqual(empty_company.equity_transaction_count, 0)
        self.assertEqual(empty_company.equity_shareholders_count, 0)
        empty_graph = json.loads(empty_company.equity_kanban_dashboard_graph)
        self.assertTrue(empty_graph[0]["is_sample_data"])

        action = company.open_equity_dashboard()
        self.assertEqual(action.get("type"), "ir.actions.client")
        self.assertEqual(action["tag"], "equity.CapTable")
        self.assertEqual(action["context"]["default_partner_id"], company.id)

        second_company = self._company_partner("Second Issuer", currency=self.usd)
        self._transaction(second_company, data["clara"], data["common"], 5)
        dashboard = self.env["res.partner"].open_equity_dashboard()
        self.assertEqual(dashboard["type"], "ir.actions.act_window")
        self.assertEqual(dashboard["res_model"], "res.partner")
        dashboard_view = self.env.ref("equity.view_partner_equity_kanban")
        self.assertEqual(dashboard["views"][0][0], dashboard_view.id)

        self.assertEqual(company.action_open_cap_table()["tag"], "equity.CapTable")
        self.assertEqual(company.action_open_valuation_list()["res_model"], "equity.valuation")
        self.assertEqual(company.action_open_transaction_list()["res_model"], "equity.transaction")

        token = company._equity_ensure_token()
        self.assertTrue(token)
        self.assertEqual(company._equity_ensure_token(), token)
        self.assertEqual(company._get_equity_url_params(), {"access_token": token})


@_equity_tests.tagged("post_install", "-at_install")
class TestEquityUboAndMail(EquityBackendCase):
    def test_scenario_a3_ubo_registry_and_submission(self):
        company = self._company_partner("UBO Company", currency=self.usd)
        company.write(
            {
                "equity_legal_form": "Public Benefit Corporation",
                "equity_formation_date": date(2021, 3, 15),
                "email": "ubo.company@example.com",
            }
        )
        holder1 = self._holder("UBO Holder One", email="holder.one@example.com")
        holder2 = self._holder("UBO Holder Two", email="holder.two@example.com")
        other_company = self.env["res.company"].create({"name": "UBO Scope Company B"})
        foreign_holder = self.env["res.partner"].create(
            {"name": "UBO Foreign Holder", "company_id": other_company.id}
        )
        ubo1 = self.env["equity.ubo"].create(
            {
                "partner_id": company.id,
                "holder_id": holder1.id,
                "control_method": "co_1",
                "ownership": 40.0,
                "voting_rights": 34.0,
            }
        )
        ubo2 = self.env["equity.ubo"].create(
            {
                "partner_id": company.id,
                "holder_id": holder2.id,
                "control_method": "co_3",
                "auth_rep_role": "ceo",
            }
        )
        self.assertTrue(ubo1.has_percentages)
        self.assertFalse(ubo1.has_auth_rep_role)
        self.assertFalse(ubo2.has_percentages)
        self.assertTrue(ubo2.has_auth_rep_role)

        with mute_logger("odoo.sql_db"), self.assertRaises(
            (IntegrityError, ValidationError)
        ), self.env.cr.savepoint():
            self.env["equity.ubo"].create(
                {
                    "partner_id": company.id,
                    "holder_id": holder1.id,
                    "control_method": "co_1",
                }
            )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.ubo"].create(
                {
                    "partner_id": company.id,
                    "holder_id": foreign_holder.id,
                    "control_method": "ngo_1",
                }
            )
        company_holder = self._holder(
            "UBO Company Holder", email="company.holder@example.com", is_company=True
        )
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.ubo"].create(
                {
                    "partner_id": company.id,
                    "holder_id": company_holder.id,
                    "control_method": "co_1",
                }
            )

        self.assertFalse(company._can_fill_ubo_portal_form())
        action = company.action_partner_ubo_send()
        self.assertEqual(action["res_model"], "equity.mail.compose.message")
        token = company.sudo().equity_access_token
        self.assertTrue(token)
        self.assertTrue(company._can_fill_ubo_portal_form())
        self.assertTrue(company._ubo_portal_form_filled("Jane Doe", "Managing Director"))
        self.assertFalse(company._ubo_portal_form_filled("", "Managing Director"))
        activity_type = self.env.ref("equity.equity_ubo_form_mail_activity")
        activity = self.env["mail.activity"].search(
            [
                ("res_model", "=", RES_PARTNER_MODEL),
                ("res_id", "=", company.id),
                ("activity_type_id", "=", activity_type.id),
            ]
        )
        self.assertEqual(len(activity), 1)
        self.assertEqual(
            activity.date_deadline,
            fields.Date.context_today(self.env.user) + relativedelta(days=7),
        )
        details = company._get_ubo_contact_details()
        self.assertEqual(details["legal_form"], "Public Benefit Corporation")
        self.assertEqual(details["formation_date"], "2021-03-15")
        self.assertEqual(company._get_ubo_report_filename(), "UBO_report.pdf")

        today = fields.Date.context_today(self.env.user)
        attachment_payload = base64.b64encode(b"identity-document").decode()
        result = self.env["equity.ubo"].submit_ubo_form_data(
            company.id,
            {
                "representative_name": "Jane Doe",
                "representative_position": "Managing Director",
                "holders": [
                    {
                        "id": ubo1.id,
                        "control_method": "co_1",
                        "ownership": 55.0,
                        "voting_rights": 51.0,
                        "start_date": today.isoformat(),
                        "end_date": False,
                    },
                    {
                        "name": "New Owner",
                        "email": "new.owner@example.com",
                        "phone": "555-0100",
                        "birth_date": "1980-02-03",
                        "birth_place": "Istanbul",
                        "national_identifier": "ID-9001",
                        "pep": True,
                        "control_method": "co_3",
                        "auth_rep_role": "ceo",
                        "start_date": today.isoformat(),
                        "attachments": [
                            {
                                "name": "passport.pdf",
                                "datas": attachment_payload,
                                "mimetype": "application/pdf",
                            }
                        ],
                    },
                ],
            },
        )
        self.assertEqual(len(result["ubo_ids"]), 2)
        self.assertEqual(result["representative_name"], "Jane Doe")
        ubo1.invalidate_recordset()
        self.assertAlmostEqual(ubo1.ownership, 55.0)
        self.assertAlmostEqual(ubo1.voting_rights, 51.0)
        new_holder = self.env["res.partner"].search(
            [("email", "=", "new.owner@example.com")], limit=1
        )
        self.assertTrue(new_holder)
        self.assertFalse(new_holder.is_company)
        self.assertEqual(new_holder.birth_date, date(1980, 2, 3))
        self.assertEqual(new_holder.ubo_birth_place, "Istanbul")
        self.assertEqual(new_holder.ubo_national_identifier, "ID-9001")
        self.assertTrue(new_holder.ubo_pep)
        new_ubo = self.env["equity.ubo"].search(
            [("partner_id", "=", company.id), ("holder_id", "=", new_holder.id)]
        )
        self.assertEqual(len(new_ubo), 1)
        self.assertEqual(new_ubo.control_method, "co_3")
        self.assertEqual(new_ubo.auth_rep_role, "ceo")
        self.assertTrue(new_ubo.has_auth_rep_role)
        self.assertEqual(len(new_ubo.attachment_ids), 1)
        self.assertEqual(new_ubo.attachment_ids.name, "passport.pdf")
        self.assertEqual(new_ubo.attachment_ids.raw.content, b"identity-document")

        report_attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", RES_PARTNER_MODEL),
                ("res_id", "=", company.id),
                ("name", "=", "UBO_report.pdf"),
            ]
        )
        self.assertEqual(len(report_attachment), 1)
        self.assertEqual(report_attachment.mimetype, "application/pdf")
        self.assertTrue(report_attachment.raw.content)

        self.assertFalse(company._can_fill_ubo_portal_form())
        self.assertFalse(company._ubo_portal_form_filled("Jane Doe", "Managing Director"))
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
        with self._expect_failure_and_rollback(ValidationError):
            self.env["equity.ubo"].submit_ubo_form_data(
                company.id,
                [
                    {
                        "holder_id": new_holder.id,
                        "control_method": "co_1",
                        "start_date": today.isoformat(),
                    }
                ],
            )

    def test_scenario_a3_mail_composer_sends_tokenized_links(self):
        today = fields.Date.context_today(self.env.user)
        company = self._company_partner(
            "Mail Company", currency=self.usd, email="mail.company@example.com"
        )
        holder = self._holder("Mail Holder", email="mail.holder@example.com")
        common, _preferred, _options = self._classes()
        transaction = self._transaction(company, holder, common, 100, date=today)
        action = transaction.action_transaction_send()
        self.assertEqual(action["res_model"], "equity.mail.compose.message")
        context = action["context"]
        self.assertEqual(context["default_model"], "equity.transaction")
        self.assertIn(
            f"/my/equity/{company.id}?access_token=",
            context["default_equity_button_url"],
        )
        self.assertTrue(holder.sudo().equity_access_token)

        fields_list = [
            "model",
            "res_ids",
            "template_id",
            "subject",
            "body",
            "author_id",
            "email_from",
            "partner_ids",
            "equity_button_text",
            "equity_button_url",
        ]
        defaults = (
            self.env["equity.mail.compose.message"]
            .with_context(**context)
            .default_get(fields_list)
        )
        wizard = self.env["equity.mail.compose.message"].create(defaults)
        self.assertTrue(wizard.subject)
        self.assertTrue(wizard.body)
        self.assertEqual(wizard.partner_ids, holder)
        self.assertTrue(wizard.partner_ids_all_have_email)
        self.assertIn("href", str(wizard.equity_button))
        result = wizard.action_send_mail()
        self.assertEqual(result["type"], "ir.actions.act_window_close")
        messages = transaction.message_ids.filtered(
            lambda message: "/my/equity/" in (message.body or "")
        )
        self.assertTrue(messages, "The rendered invitation must include the portal link")

        no_email_holder = self._holder("Mail Holder Without Email")
        no_email_wizard = self.env["equity.mail.compose.message"].create(
            {
                "model": "equity.transaction",
                "res_ids": str([transaction.id]),
                "partner_ids": [Command.set([no_email_holder.id])],
                "equity_button_text": "Open Equity Portal",
                "equity_button_url": "/my/equity",
                "author_id": self.env.user.partner_id.id,
            }
        )
        with self.assertRaises(UserError):
            no_email_wizard.action_send_mail()

        ubo_action = company.action_partner_ubo_send()
        ubo_context = ubo_action["context"]
        ubo_defaults = (
            self.env["equity.mail.compose.message"]
            .with_context(**ubo_context)
            .default_get(fields_list)
        )
        ubo_wizard = self.env["equity.mail.compose.message"].create(ubo_defaults)
        self.assertEqual(ubo_wizard.partner_ids, company)
        self.assertIn("/my/ubo?", ubo_wizard.equity_button_url)
        ubo_wizard.action_send_mail()
        ubo_messages = company.message_ids.filtered(
            lambda message: "/my/ubo?" in (message.body or "")
        )
        self.assertTrue(ubo_messages, "The rendered UBO request must include the UBO link")


@_equity_tests.tagged("post_install", "-at_install")
class TestEquitySecurity(EquityBackendCase):
    def _seed_two_companies(self):
        data_a = self._seed_company("Security Company A")
        company_b_record = self.env["res.company"].create({"name": "Security Company B"})
        company_b = self._company_partner(
            "Security Company B", company=company_b_record, currency=self.usd
        )
        holder_b = self._holder("Security Company B Holder", email="b.holder@example.com")
        common = data_a["common"]
        tx_b = self._transaction(company_b, holder_b, common, 100, date=data_a["today"])
        valuation_b = self.env["equity.valuation"].create(
            {
                "partner_id": company_b.id,
                "date": data_a["today"],
                "valuation": 20000.0,
            }
        )
        ubo_b = self.env["equity.ubo"].create(
            {
                "partner_id": company_b.id,
                "holder_id": holder_b.id,
                "control_method": "co_1",
                "ownership": 100.0,
            }
        )
        cap_rows_b = self.env["equity.cap.table"].search(
            [("partner_id", "=", company_b.id)]
        )
        return {
            "data_a": data_a,
            "company_b": company_b,
            "company_b_record": company_b_record,
            "holder_b": holder_b,
            "common": common,
            "tx_b": tx_b,
            "valuation_b": valuation_b,
            "ubo_b": ubo_b,
            "cap_rows_b": cap_rows_b,
        }

    def test_scenario_a11_rbac_and_multi_company_isolation(self):
        seed = self._seed_two_companies()
        data_a = seed["data_a"]
        company_a = data_a["company"]
        company_b = seed["company_b"]
        common = seed["common"]
        today = data_a["today"]
        amount_tx = data_a["transactions"]["clara"]

        outsider = self._holder("Security Outsider", email="outsider@example.com")
        other_tx_a = self._transaction(company_a, outsider, common, 25, date=today)

        portal_user = _equity_tests.new_test_user(
            self.env,
            login="equity_portal_rbac",
            password="equity_portal_rbac",
            groups="base.group_portal",
            partner_id=data_a["clara"].id,
        )
        portal_transactions = (
            self.env["equity.transaction"]
            .with_user(portal_user)
            .search([])
        )
        self.assertIn(amount_tx, portal_transactions)
        self.assertNotIn(other_tx_a, portal_transactions)
        self.assertNotIn(seed["tx_b"], portal_transactions)
        with self.assertRaises(AccessError):
            other_tx_a.with_user(portal_user).read(["date"])
        with self._expect_failure_and_rollback(AccessError):
            self.env["equity.transaction"].with_user(portal_user).create(
                {
                    "partner_id": company_a.id,
                    "transaction_type": "issuance",
                    "security_class_id": common.id,
                    "securities": 1,
                    "subscriber_id": data_a["clara"].id,
                }
            )

        company_a_record = self.env.company
        viewer_user = _equity_tests.new_test_user(
            self.env,
            login="equity_viewer_rbac",
            password="equity_viewer_rbac",
            groups="base.group_user,equity.group_equity_viewer",
            company_id=company_a_record.id,
            company_ids=[Command.set([company_a_record.id])],
        )
        viewer_tx = self.env["equity.transaction"].with_user(viewer_user).search([])
        self.assertIn(amount_tx, viewer_tx)
        self.assertNotIn(seed["tx_b"], viewer_tx)
        self.assertEqual(
            self.env["equity.transaction"]
            .with_user(viewer_user)
            .search_count([("partner_id", "=", company_b.id)]),
            0,
        )
        with self.assertRaises(AccessError):
            seed["tx_b"].with_user(viewer_user).read(["date"])
        with self.assertRaises(AccessError):
            seed["valuation_b"].with_user(viewer_user).read(["valuation"])
        with self.assertRaises(AccessError):
            seed["ubo_b"].with_user(viewer_user).read(["ownership"])
        viewer_cap_rows = self.env["equity.cap.table"].with_user(viewer_user).search([])
        self.assertTrue(viewer_cap_rows)
        self.assertFalse(any(row.partner_id == company_b for row in viewer_cap_rows))
        self.assertEqual(
            self.env["equity.cap.table"]
            .with_user(viewer_user)
            .search_count([("partner_id", "=", company_b.id)]),
            0,
        )
        with self._expect_failure_and_rollback(AccessError):
            self.env["equity.transaction"].with_user(viewer_user).create(
                {
                    "partner_id": company_a.id,
                    "transaction_type": "issuance",
                    "security_class_id": common.id,
                    "securities": 1,
                    "subscriber_id": data_a["clara"].id,
                }
            )
        with self._expect_failure_and_rollback(AccessError):
            amount_tx.with_user(viewer_user).write({"notes": "not allowed"})
        with self._expect_failure_and_rollback(AccessError):
            amount_tx.with_user(viewer_user).unlink()
        with self._expect_failure_and_rollback(AccessError):
            self.env["equity.security.class"].with_user(viewer_user).create(
                {"name": "Viewer Forbidden Class", "class_type": "shares"}
            )

        manager_user = _equity_tests.new_test_user(
            self.env,
            login="equity_manager_rbac",
            password="equity_manager_rbac",
            groups="base.group_user,equity.group_equity_manager",
            company_id=company_a_record.id,
            company_ids=[Command.set([company_a_record.id])],
        )
        manager_tx = self.env["equity.transaction"].with_user(manager_user).create(
            {
                "partner_id": company_a.id,
                "transaction_type": "issuance",
                "date": today,
                "security_class_id": common.id,
                "securities": 5,
                "subscriber_id": data_a["clara"].id,
                "security_price": 1.0,
            }
        )
        self.assertTrue(manager_tx)
        manager_tx.with_user(manager_user).write({"notes": "Manager note"})
        self.assertEqual(manager_tx.notes, "Manager note")
        with self._expect_failure_and_rollback(ValidationError):
            manager_tx.with_user(manager_user).write({"securities": 0})
        with self._expect_failure_and_rollback(AccessError):
            manager_tx.with_user(manager_user).unlink()
        with self._expect_failure_and_rollback(AccessError):
            data_a["valuation"].with_user(manager_user).unlink()
        with self._expect_failure_and_rollback(AccessError):
            common.with_user(manager_user).unlink()
        with self.assertRaises(AccessError):
            seed["tx_b"].with_user(manager_user).read(["date"])
        with self._expect_failure_and_rollback(AccessError):
            self.env["equity.transaction"].with_user(manager_user).create(
                {
                    "partner_id": company_b.id,
                    "transaction_type": "issuance",
                    "date": today,
                    "security_class_id": common.id,
                    "securities": 5,
                    "subscriber_id": seed["holder_b"].id,
                }
            )
        manager_holder = self._holder(
            "Manager UBO Holder", email="manager.ubo@example.com"
        )
        manager_ubo = self.env["equity.ubo"].with_user(manager_user).create(
            {
                "partner_id": company_a.id,
                "holder_id": manager_holder.id,
                "control_method": "co_1",
                "ownership": 1.0,
            }
        )
        self.assertTrue(manager_ubo)
        manager_ubo.with_user(manager_user).unlink()

        admin_user = self.env.ref("base.user_admin")
        if not admin_user.has_group("base.group_system"):
            admin_user.write(
                {"group_ids": [Command.link(self.env.ref("base.group_system").id)]}
            )
        manager_tx.with_user(admin_user).unlink()
        self.assertFalse(manager_tx.exists())
