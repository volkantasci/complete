# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


class EsgCaseBase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")
        cls.eur = cls.env.ref("base.EUR")
        cls.usd.active = True
        cls.eur.active = True
        cls.company = (cls.env["res.company"].create(
            {"name": "Verdant Grid Industries", "currency_id": cls.usd.id}
        ))
        admin = cls.env.ref("base.user_admin").sudo()
        admin.write({"company_ids": [Command.link(cls.company.id)]})
        cls.env.user.company_ids = [Command.link(cls.company.id)]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.co_env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        cls.exp_acc = cls._account("expense")
        cls.inc_acc = cls._account("income")
        cls.vendor = cls.co_env["res.partner"].create({"name": "Alpine Energy Supply"})
        cls.vendor2 = cls.co_env["res.partner"].create({"name": "Boreal Materials"})
        cls.kwh = cls.env.ref("uom.product_uom_kwh")
        cls.joule = cls.env.ref("esg.product_uom_j")
        cls.category = cls.co_env["product.category"].create({"name": "ESG Test Category"})

    @classmethod
    def _account(cls, account_type):
        return cls.env["account.account"].search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", account_type)], limit=1
        )

    @classmethod
    def _product(cls, name, category=None, uom=None):
        return cls.co_env["product.product"].create(
            {
                "name": name,
                "type": "service",
                "categ_id": (category or cls.category).id,
                "uom_id": (uom or cls.kwh).id,
            }
        )

    @classmethod
    def _factor(cls, name, source_xmlid, value=1.0, **extra):
        vals = {
            "name": name,
            "source_id": cls.co_env.ref(source_xmlid).id,
            "compute_method": extra.pop("compute_method", "physically"),
            "uom_id": extra.pop("uom_id", cls.kwh.id),
            "esg_uncertainty_value": extra.pop("uncertainty", 0.2),
        }
        vals.update(extra)
        if "gas_line_ids" not in vals:
            vals["gas_line_ids"] = [
                Command.create(
                    {"gas_id": cls.co_env.ref("esg.esg_gas_co2").id, "quantity": value}
                )
            ]
        return cls.co_env["esg.emission.factor"].create(vals)

    @classmethod
    def _create_invoice(
        cls,
        partner,
        product,
        qty,
        price,
        dt,
        move_type="in_invoice",
        account=None,
        currency=None,
    ):
        vals = {
            "move_type": move_type,
            "partner_id": partner.id,
            "invoice_date": dt,
            "date": dt,
            "currency_id": (currency or cls.usd).id,
            "invoice_line_ids": [
                Command.create(
                    {
                        "product_id": product.id,
                        "name": product.name,
                        "quantity": qty,
                        "price_unit": price,
                        "account_id": (account or cls.exp_acc).id,
                        "tax_ids": [Command.clear()],
                    }
                )
            ],
        }
        move = cls.co_env["account.move"].create(vals)
        move.action_post()
        return move

    @classmethod
    def _make_user(cls, login, group_xmlids):
        return cls.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": login,
                "login": login,
                "email": f"{login}@example.com",
                "company_id": cls.company.id,
                "company_ids": [Command.set([cls.company.id])],
                "group_ids": [Command.set([cls.env.ref(x).id for x in group_xmlids])],
            }
        )

    def _emission_for(self, factor, quantity, dt="2026-06-15", **extra):
        vals = {
            "name": f"Manual {factor.name}",
            "company_id": self.company.id,
            "date": dt,
            "esg_emission_factor_id": factor.id,
            "quantity": quantity,
        }
        vals.update(extra)
        return self.co_env["esg.other.emission"].create(vals)


@tagged("post_install", "-at_install")
class TestEsgCore(EsgCaseBase):
    def test_01_seed_data_templates_and_uninstall_hook(self):
        self.assertEqual(self.env["esg.gas"].search_count([]), 34)
        self.assertEqual(self.env["esg.emission.source"].search_count([]), 22)
        self.assertEqual(self.env["esg.esrs"].search_count([]), 72)
        self.assertEqual(
            self.env["esg.esrs"].search_count([("category", "=", "1_environment")]), 30
        )
        self.assertTrue(self.co_env.ref("esg.esg_gas_co2").is_mandatory_gas)
        with self.assertRaises(UserError):
            self.co_env.ref("esg.esg_gas_co2").unlink()
        self.assertEqual(self.kwh.relative_factor, 3600000.0)
        self.assertEqual(self.kwh.relative_uom_id, self.joule)
        roots = self.env["knowledge.article"].search(
            [("is_esg_report_template", "=", True), ("parent_id", "=", False)]
        )
        self.assertEqual(len(roots), 2)
        gallery_ids = {
            template["id"]
            for category in self.env["knowledge.article"].get_available_templates()["categories"]
            for template in category["templates"]
        }
        self.assertFalse(gallery_ids & set(roots.ids))
        from odoo.addons.esg.hooks import uninstall_hook

        uninstall_hook(self.env)
        self.assertEqual(self.kwh.relative_factor, 1.0)
        self.assertFalse(self.kwh.relative_uom_id)

    def test_02_emission_factor_gas_composition_and_other_emission(self):
        factor = self._factor(
            "Power Mix",
            "esg.esg_emission_source_direct_1",
            gas_line_ids=[
                Command.create(
                    {
                        "gas_id": self.co_env.ref("esg.esg_gas_co2").id,
                        "quantity": 1.0,
                        "activity_type_id": self.co_env.ref("esg.esg_activity_type_energy").id,
                    }
                ),
                Command.create(
                    {"gas_id": self.co_env.ref("esg.esg_gas_ch4").id, "quantity": 0.1}
                ),
            ],
        )
        self.assertAlmostEqual(factor.esg_emissions_value, 3.8, places=6)
        self.assertEqual(len(factor.gas_line_ids), 2)
        self.assertIn("kgCO2e", factor.unit_name)
        self.assertEqual(factor.activity_type_ids, self.co_env.ref("esg.esg_activity_type_energy"))
        emission = self._emission_for(factor, quantity=10)
        self.assertAlmostEqual(emission.esg_emission_multiplicator, 10.0, places=6)
        self.assertAlmostEqual(emission.esg_emissions_value, 38.0, places=6)
        self.assertAlmostEqual(emission.esg_uncertainty_absolute_value, 7.6, places=6)
        self.assertEqual(factor.nb_linked_emissions, 1)
        emission.write({"uom_id": self.joule.id, "quantity": 3600000})
        self.assertAlmostEqual(emission.esg_emission_multiplicator, 1.0, places=6)
        self.assertAlmostEqual(emission.esg_emissions_value, 3.8, places=6)
        monetary = self._factor(
            "Spend Factor",
            "esg.esg_emission_source_indirect_1",
            value=2.0,
            compute_method="monetary",
            uom_id=False,
            currency_id=self.eur.id,
        )
        self._emission_for(monetary, quantity=50)
        register = self.co_env["esg.carbon.emission.report"].search(
            [("company_id", "=", self.company.id), ("esg_emission_factor_id", "=", factor.id)]
        )
        self.assertTrue(any(row.id > 0 for row in register))

    def test_03_assignation_rules_auto_learning_cleanup_and_register(self):
        account = self.co_env["account.account"].create(
            {
                "name": "ESG Specific Expense",
                "code": "699901",
                "account_type": "expense",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        product = self._product("Specific Power Product")
        general_factor = self._factor(
            "General Account Factor", "esg.esg_emission_source_indirect_1", 1.0
        )
        specific_factor = self._factor(
            "Specific Key Factor", "esg.esg_emission_source_direct_1", 2.0
        )
        rule_general = self.co_env["esg.assignation.line"].create(
            {"esg_emission_factor_id": general_factor.id, "account_id": account.id}
        )
        self.assertTrue(rule_general.id)
        self.co_env["esg.assignation.line"].create(
            {
                "esg_emission_factor_id": specific_factor.id,
                "account_id": account.id,
                "partner_id": self.vendor.id,
                "product_id": product.id,
                "product_category_id": self.category.id,
            }
        )
        move = self._create_invoice(
            self.vendor, product, 10, 2.0, date(2026, 6, 15), account=account
        )
        line = move.invoice_line_ids[0]
        self.assertEqual(line.esg_emission_factor_id, specific_factor)
        self.assertAlmostEqual(line.esg_emission_multiplicator, 10.0, places=6)
        self.assertAlmostEqual(line.esg_emissions_value, 20.0, places=6)
        other_category = self.co_env["product.category"].create({"name": "Other Cat"})
        other_product = self._product("Other Product", category=other_category)
        move_other = self._create_invoice(
            self.vendor2, other_product, 5, 1.0, date(2026, 6, 16), account=account
        )
        self.assertEqual(move_other.invoice_line_ids[0].esg_emission_factor_id, general_factor)

        # Manual assignment learns a rule for a fresh combination.
        fresh_account = self.co_env["account.account"].create(
            {
                "name": "ESG Learn Expense",
                "code": "699902",
                "account_type": "expense",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        fresh_product = self._product("Learn Product")
        learn_factor = self._factor("Learned Factor", "esg.esg_emission_source_indirect_1", 1.5)
        move_learn = self._create_invoice(
            self.vendor, fresh_product, 1, 1.0, date(2026, 6, 17), account=fresh_account
        )
        learn_line = move_learn.invoice_line_ids[0]
        self.assertFalse(learn_line.esg_emission_factor_id)
        learn_line.write({"esg_emission_factor_id": learn_factor.id})
        learned_rule = self.co_env["esg.assignation.line"].search(
            [
                ("account_id", "=", fresh_account.id),
                ("partner_id", "=", self.vendor.id),
                ("product_id", "=", fresh_product.id),
                ("product_category_id", "=", self.category.id),
            ]
        )
        self.assertEqual(len(learned_rule), 1)
        self.assertEqual(learned_rule.esg_emission_factor_id, learn_factor)
        move_again = self._create_invoice(
            self.vendor, fresh_product, 2, 1.0, date(2026, 6, 18), account=fresh_account
        )
        self.assertEqual(move_again.invoice_line_ids[0].esg_emission_factor_id, learn_factor)

        # Credit note negation and register editing.
        refund = self._create_invoice(
            self.vendor,
            fresh_product,
            2,
            1.0,
            date(2026, 6, 19),
            move_type="in_refund",
            account=fresh_account,
        )
        refund_line = refund.invoice_line_ids[0]
        refund_line.with_context(esg_skip_rule_learning=True).write(
            {"esg_emission_factor_id": learn_factor.id}
        )
        self.assertAlmostEqual(refund_line.esg_emission_multiplicator, -2.0, places=6)
        self.assertAlmostEqual(refund_line.esg_emissions_value, -3.0, places=6)

        Register = self.co_env["esg.carbon.emission.report"]
        negative_row = Register.browse(-refund_line.id)
        self.assertTrue(negative_row.exists())
        self.assertAlmostEqual(negative_row.esg_emissions_value, -3.0, places=6)
        with self.assertRaises(UserError):
            negative_row.unlink()
        with self.assertRaises(UserError):
            negative_row.copy()
        positive_row = Register.create(
            {
                "name": "Register Manual",
                "company_id": self.company.id,
                "date": date(2026, 6, 20),
                "esg_emission_factor_id": learn_factor.id,
                "quantity": 4,
            }
        )
        self.assertGreater(positive_row.id, 0)
        self.assertAlmostEqual(positive_row.esg_emissions_value, 6.0, places=6)
        positive_row.write({"name": "Register Manual Edited", "quantity": 8})
        self.assertEqual(
            self.co_env["esg.other.emission"].browse(positive_row.id).name,
            "Register Manual Edited",
        )
        self.assertAlmostEqual(positive_row.esg_emissions_value, 12.0, places=6)
        copied = positive_row.copy()
        self.assertNotEqual(copied.id, positive_row.id)
        copied.unlink()
        positive_row.unlink()

        # Account cleanup removes rules and link factors when type becomes invalid.
        cleanup_account = self.co_env["account.account"].create(
            {
                "name": "ESG Cleanup Asset",
                "code": "699903",
                "account_type": "asset_fixed",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        cleanup_factor = self._factor("Cleanup Factor", "esg.esg_emission_source_direct_1", 1.0)
        self.co_env["esg.assignation.line"].create(
            {"esg_emission_factor_id": cleanup_factor.id, "account_id": cleanup_account.id}
        )
        cleanup_move = self._create_invoice(
            self.vendor, fresh_product, 1, 1.0, date(2026, 6, 21), account=cleanup_account
        )
        cleanup_line = cleanup_move.invoice_line_ids[0]
        cleanup_line.write({"esg_emission_factor_id": cleanup_factor.id})
        cleanup_account.write({"account_type": "income"})
        self.assertFalse(
            self.co_env["esg.assignation.line"].search([("account_id", "=", cleanup_account.id)])
        )
        self.assertFalse(cleanup_line.esg_emission_factor_id)
        warning = cleanup_account._onchange_account_type()
        self.assertTrue(warning)
        self.assertIn("warning", warning)

    def test_04_carbon_footprint_report_gas_filter_and_audit(self):
        direct_factor = self._factor(
            "Direct Mix",
            "esg.esg_emission_source_direct_1",
            gas_line_ids=[
                Command.create({"gas_id": self.co_env.ref("esg.esg_gas_co2").id, "quantity": 1.0}),
                Command.create({"gas_id": self.co_env.ref("esg.esg_gas_ch4").id, "quantity": 0.1}),
            ],
        )
        indirect_factor = self._factor(
            "Indirect Mix",
            "esg.esg_emission_source_indirect_1",
            gas_line_ids=[
                Command.create({"gas_id": self.co_env.ref("esg.esg_gas_co2").id, "quantity": 2.0}),
                Command.create({"gas_id": self.co_env.ref("esg.esg_gas_n2o").id, "quantity": 0.01}),
            ],
        )
        travel_factor = self._factor(
            "Travel Factor",
            "esg.esg_emission_source_upstream_6",
            gas_line_ids=[
                Command.create({"gas_id": self.co_env.ref("esg.esg_gas_co2").id, "quantity": 1.5})
            ],
        )
        self._emission_for(direct_factor, 1000, dt="2026-04-10")
        self._emission_for(indirect_factor, 1000, dt="2026-04-11")
        self._emission_for(travel_factor, 2000, dt="2026-04-12")
        product = self._product("Electricity Product")
        bill = self._create_invoice(
            self.vendor, product, 1000, 1.0, date(2026, 4, 13), account=self.exp_acc
        )
        bill.invoice_line_ids[0].with_context(esg_skip_rule_learning=True).write(
            {"esg_emission_factor_id": indirect_factor.id}
        )
        self.assertAlmostEqual(bill.invoice_line_ids[0].esg_emissions_value, 4650.0, places=3)
        report = self.co_env.ref("esg.carbon_report")
        rng = {
            "date": {
                "mode": "range",
                "filter": "custom",
                "date_from": "2026-01-01",
                "date_to": "2026-12-31",
            }
        }
        base_info = report.get_report_information(rng)
        scope_line = next(line for line in base_info["lines"] if line["name"] == "Scope 1: Direct")
        self.assertTrue(scope_line["unfoldable"])
        children = report.get_expanded_lines(
            base_info["options"],
            scope_line["id"],
            expand_function_name=scope_line.get("expand_function"),
        )
        self.assertTrue(children)
        self.assertEqual(children[0]["parent_id"], scope_line["id"])
        info = report.get_report_information({**rng, "unfold_all": True})
        columns = [column["name"] for column in info["options"]["columns"]]
        self.assertIn("CO2 (t)", columns)
        self.assertIn("Total (t CO2e)", columns)
        total_line = next(
            line for line in info["lines"] if line["name"] == "Total Carbon Footprint"
        )
        expected_total_index = columns.index("Total (t CO2e)")
        self.assertAlmostEqual(
            total_line["columns"][expected_total_index]["no_format"], 16.1, places=2
        )
        co2_index = columns.index("CO2 (t)")
        self.assertAlmostEqual(total_line["columns"][co2_index]["no_format"], 8.0, places=2)
        filtered = report.get_report_information(
            {**rng, "carbon_report_selected_gas": ["ch4"], "unfold_all": True}
        )
        filtered_columns = [column["name"] for column in filtered["options"]["columns"]]
        self.assertEqual(filtered_columns, ["CH4 (t)", "Total (t CO2e)"])
        filtered_total = next(
            line for line in filtered["lines"] if line["name"] == "Total Carbon Footprint"
        )
        self.assertAlmostEqual(filtered_total["columns"][0]["no_format"], 2.8, places=2)
        factor_line = next(line for line in info["lines"] if line["name"] == direct_factor.name)
        cell = factor_line["columns"][0]
        self.assertTrue(cell["auditable"])
        action = report.action_audit_cell(info["options"], cell)
        self.assertEqual(action["res_model"], "esg.carbon.emission.report")
        self.assertEqual(action["name"], "Audit Emissions")
        self.assertIn(("esg_emission_factor_id", "=", direct_factor.id), action["domain"])
        self.assertIn(("scope", "=", "direct"), action["domain"])

    def test_05_non_esg_accountant_can_post_invoice_with_assignation_rule(self):
        account = self.co_env["account.account"].create(
            {
                "name": "ESG Plain Accountant Expense",
                "code": "699904",
                "account_type": "expense",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        product = self._product("Plain Accountant Power")
        factor = self._factor(
            "Plain Accountant Factor", "esg.esg_emission_source_indirect_1", 1.0
        )
        self.co_env["esg.assignation.line"].create(
            {"esg_emission_factor_id": factor.id, "account_id": account.id}
        )
        accountant = self._make_user(
            "esg_plain_accountant",
            ["base.group_user", "account.group_account_invoice"],
        )
        move = self.co_env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.vendor.id,
                "invoice_date": date(2026, 6, 15),
                "date": date(2026, 6, 15),
                "currency_id": self.usd.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "name": product.name,
                            "quantity": 10,
                            "price_unit": 2.0,
                            "account_id": account.id,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        move.with_user(accountant).with_company(self.company).action_post()
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.invoice_line_ids[0].esg_emission_factor_id, factor)
