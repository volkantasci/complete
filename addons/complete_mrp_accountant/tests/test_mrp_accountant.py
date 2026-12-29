# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the complete_mrp_accountant settings bridge.

Covers the WIP account fields on res.config.settings, per-company persistence,
the WIP wizard shortcut, the valued-locations action/context and the product
category valuation shortcut, plus the settings view anchors.
"""

from __future__ import annotations

import ast
from pathlib import Path

from lxml import etree
from odoo.tests import TransactionCase, tagged


def _po_unquote(line):
    body = line.strip()[1:-1]
    return (
        body.replace("\\n", "\n")
        .replace('\\"', '"')
        .replace("\\\\", "\\")
    )


@tagged("post_install", "-at_install")
class TestMrpAccountantSettings(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Other modules' tests in a combined run may strip groups from the shared
        # test user; grant the groups this module's settings views/menus need.
        cls.env.user.group_ids |= (
            cls.env.ref("account.group_account_manager")
            | cls.env.ref("account.group_account_user")
            | cls.env.ref("mrp.group_mrp_manager")
        )
        cls.company = cls.env.company
        cls.company_a = cls.env["res.company"].create(
            {
                "name": "Complete MRP Accountant A",
                "country_id": cls.env.ref("base.tr").id,
            }
        )
        cls.company_b = cls.env["res.company"].create(
            {
                "name": "Complete MRP Accountant B",
                "country_id": cls.env.ref("base.tr").id,
            }
        )
        Account = cls.env["account.account"]
        cls.wip_accounts = {}
        for company in (cls.company_a, cls.company_b):
            wip = Account.with_company(company).create(
                {
                    "code": "151010",
                    "name": f"Üretim WIP Hesabı - {company.name}",
                    "account_type": "asset_current",
                }
            )
            overhead = Account.with_company(company).create(
                {
                    "code": "730010",
                    "name": f"Üretim WIP Genel Gider Hesabı - {company.name}",
                    "account_type": "expense",
                }
            )
            cls.wip_accounts[company.id] = (wip, overhead)

    def _settings_for(self, company):
        return self.env["res.config.settings"].with_company(company).create(
            {"company_id": company.id}
        )

    def _admin_env(self):
        """A superuser environment with the admin/settings groups, independent of
        whatever other tests in the suite changed on the default test user."""
        admin = self.env.ref("base.user_admin")
        admin.group_ids |= (
            self.env.ref("account.group_account_manager")
            | self.env.ref("account.group_account_user")
            | self.env.ref("mrp.group_mrp_manager")
        )
        return self.env(user=admin, su=True, context=dict(self.env.context))

    def _view_arch(self):
        env = self._admin_env()
        return env["res.config.settings"].get_views([(False, "form")])["views"]["form"]["arch"]

    def test_01_fields_are_exposed_and_have_help(self):
        fields = self.env["res.config.settings"]._fields
        for fname in (
            "account_production_wip_account_id",
            "account_production_wip_overhead_account_id",
        ):
            field = fields[fname]
            self.assertEqual(field.type, "many2one")
            self.assertEqual(field.comodel_name, "account.account")
            self.assertTrue(field.related.endswith(fname))
            self.assertFalse(field.readonly)
            self.assertTrue(field.help)
        # The fields mirror the CE company fields without redefining them.
        company_fields = self.env["res.company"]._fields
        self.assertIn("account_production_wip_account_id", company_fields)
        self.assertIn("account_production_wip_overhead_account_id", company_fields)

    def test_02_settings_form_contains_the_new_blocks(self):
        arch = self._view_arch()
        root = etree.fromstring(arch.encode())
        wip_block = root.xpath(
            "//block[@name='complete_mrp_wip_accounting_setting_container']"
        )
        self.assertEqual(len(wip_block), 1)
        mrp_app = wip_block[0].xpath("ancestor::app")
        self.assertEqual([app.get("name") for app in mrp_app], ["mrp"])
        # The CE MRP app carries the manager group; the block lives under it and
        # inherits the same visibility (as CE does for Manufacturing settings).
        mrp_view = self.env.ref("mrp.res_config_settings_view_form")
        self.assertIn('groups="mrp.group_mrp_manager"', mrp_view.arch_db or "")
        for fname in (
            "account_production_wip_account_id",
            "account_production_wip_overhead_account_id",
        ):
            self.assertEqual(len(wip_block[0].xpath(f".//field[@name='{fname}']")), 1)

        valuation_block = root.xpath(
            "//block[@name='complete_inventory_valuation_setting_container']"
        )
        self.assertEqual(len(valuation_block), 1)
        valuation_app = valuation_block[0].xpath("ancestor::app")
        self.assertEqual([app.get("name") for app in valuation_app], ["account"])
        for method in (
            "action_stock_open_valued_locations",
            "action_open_inventory_valuation_categories",
        ):
            self.assertEqual(
                len(valuation_block[0].xpath(f".//button[@name='{method}']")), 1
            )
        actions = wip_block[0].xpath(".//button[@type='action']")
        self.assertEqual(len(actions), 1)

    def test_03_saving_persists_per_company(self):
        wip_a, overhead_a = self.wip_accounts[self.company_a.id]
        wip_b, overhead_b = self.wip_accounts[self.company_b.id]
        settings_a = self._settings_for(self.company_a)
        settings_a.write(
            {
                "account_production_wip_account_id": wip_a.id,
                "account_production_wip_overhead_account_id": overhead_a.id,
            }
        )
        settings_b = self._settings_for(self.company_b)
        settings_b.write(
            {
                "account_production_wip_account_id": wip_b.id,
                "account_production_wip_overhead_account_id": overhead_b.id,
            }
        )
        self.env.flush_all()

        self.assertEqual(self.company_a.account_production_wip_account_id, wip_a)
        self.assertEqual(self.company_a.account_production_wip_overhead_account_id, overhead_a)
        self.assertEqual(self.company_b.account_production_wip_account_id, wip_b)
        self.assertEqual(self.company_b.account_production_wip_overhead_account_id, overhead_b)

        # The settings form of each company reads back its own values.
        self.assertEqual(
            self._settings_for(self.company_a).account_production_wip_account_id, wip_a
        )
        self.assertEqual(
            self._settings_for(self.company_b).account_production_wip_account_id, wip_b
        )
        # Clearing a value on one company does not touch the other company.
        settings_a = self._settings_for(self.company_a)
        settings_a.write({"account_production_wip_account_id": False})
        self.env.flush_all()
        self.assertFalse(self.company_a.account_production_wip_account_id)
        self.assertEqual(self.company_b.account_production_wip_account_id, wip_b)

    def test_04_account_domain_excludes_off_balance_receivable_payable(self):
        field = self.env["res.config.settings"]._fields["account_production_wip_account_id"]
        domain = ast.literal_eval(field.domain)
        self.assertEqual(domain[0][0], "account_type")
        self.assertEqual(domain[0][1], "not in")
        self.assertIn("off_balance", domain[0][2])
        self.assertIn("asset_receivable", domain[0][2])
        self.assertIn("liability_payable", domain[0][2])
        # A normal asset account passes the domain; a receivable does not.
        wip_a, _overhead_a = self.wip_accounts[self.company_a.id]
        receivable = self.env["account.account"].with_company(self.company_a).create(
            {
                "code": "120010",
                "name": "Alıcılar - domain test",
                "account_type": "asset_receivable",
                "reconcile": True,
            }
        )
        matched = self.env["account.account"].with_company(self.company_a).search(domain)
        self.assertIn(wip_a, matched)
        self.assertNotIn(receivable, matched)

    def test_05_valued_locations_action_target_and_search_defaults(self):
        action = self.env["ir.actions.actions"]._for_xml_id(
            "complete_mrp_accountant.action_prod_inv_location_form"
        )
        self.assertEqual(action["res_model"], "stock.location")
        self.assertEqual(action["view_mode"], "list,form")
        self.assertEqual(action["type"], "ir.actions.act_window")
        context = ast.literal_eval(action["context"])
        self.assertEqual(context.get("search_default_inventory"), 1)
        self.assertEqual(context.get("search_default_prod_inv_location"), 1)
        self.assertEqual(action["view_id"][0], self.env.ref("stock.view_location_tree2").id)
        self.assertEqual(
            action["search_view_id"][0], self.env.ref("stock.view_location_search").id
        )
        # Both search defaults exist on the CE location search view.
        search_arch = self.env["stock.location"].get_views([(False, "search")])["views"][
            "search"
        ]["arch"]
        self.assertIn('name="inventory"', search_arch)
        self.assertIn('name="prod_inv_location"', search_arch)

        settings = self._settings_for(self.company_a)
        returned = settings.action_stock_open_valued_locations()
        self.assertEqual(returned["res_model"], "stock.location")
        self.assertEqual(returned["id"], action["id"])
        self.assertEqual(ast.literal_eval(returned["context"]), context)

    def test_06_valued_locations_search_domain_returns_valued_locations(self):
        """The two filters ORed in their search group return production and inventory
        loss locations (the usages carrying a valuation account)."""
        company = self.company_a
        Location = self.env["stock.location"]
        production = Location.with_company(company).search(
            [("usage", "=", "production"), ("company_id", "=", company.id)], limit=1
        )
        if not production:
            production = Location.with_company(company).create(
                {
                    "name": "Complete Test Production",
                    "usage": "production",
                    "company_id": company.id,
                }
            )
        inventory = Location.with_company(company).search(
            [("usage", "=", "inventory"), ("company_id", "=", company.id)], limit=1
        )
        if not inventory:
            inventory = Location.with_company(company).create(
                {
                    "name": "Complete Test Inventory Loss",
                    "usage": "inventory",
                    "company_id": company.id,
                }
            )
        internal = Location.with_company(company).search(
            [("usage", "=", "internal"), ("company_id", "=", company.id)], limit=1
        )
        self.assertTrue(internal)
        domain = ["|", ("usage", "=", "production"), ("usage", "=", "inventory")]
        found = Location.with_company(company).search(domain)
        self.assertIn(production, found)
        self.assertIn(inventory, found)
        self.assertNotIn(internal, found)

    def test_07_product_category_valuation_shortcut(self):
        settings = self._settings_for(self.company_a)
        returned = settings.action_open_inventory_valuation_categories()
        self.assertEqual(returned["res_model"], "product.category")
        self.assertEqual(returned["type"], "ir.actions.act_window")
        expected = self.env["ir.actions.actions"]._for_xml_id(
            "product.product_category_action_form"
        )
        self.assertEqual(returned["id"], expected["id"])
        # CE exposes the per-category valuation fields on the category form.
        arch = self.env["product.category"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        for fname in ("property_valuation", "property_cost_method"):
            self.assertIn(f'name="{fname}"', arch)
        self.assertIn("property_stock_valuation_account_id", arch)

    def test_08_wip_wizard_shortcut_is_the_existing_ce_action(self):
        action = self.env.ref("mrp_account.action_wip_accounting")
        self.assertEqual(action.res_model, "mrp.account.wip.accounting")
        self.assertEqual(action.view_mode, "form")
        self.assertEqual(action.target, "new")
        self.assertEqual(action.binding_model_id, self.env.ref("mrp.model_mrp_production"))
        # The settings block button points at this existing action.
        arch = self._view_arch()
        root = etree.fromstring(arch.encode())
        buttons = root.xpath(
            "//block[@name='complete_mrp_wip_accounting_setting_container']//button[@type='action']"
        )
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get("name"), str(action.id))
        # The menu item opens the same action under Invoicing > Accounting > Closing.
        menu = self.env.ref("complete_mrp_accountant.menu_mrp_wip_accounting")
        self.assertEqual(menu.action, action)
        self.assertEqual(menu.parent_id, self.env.ref("account.account_closing_menu"))
        # The wizard defaults to a manual entry when no MO is selected and
        # does not post anything on its own.
        defaults = self.env["mrp.account.wip.accounting"].with_company(
            self.company_b
        ).default_get(["reference", "mo_ids"])
        self.assertIn("Manual Entry", defaults["reference"])
        self.assertEqual(
            self.env["account.move"].search_count(
                [("move_type", "=", "entry"), ("company_id", "=", self.company_b.id)]
            ),
            0,
        )

    def test_09_settings_install_and_manifest_metadata(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "complete_mrp_accountant")], limit=1
        )
        self.assertTrue(module)
        self.assertEqual(module.state, "installed")
        self.assertEqual(module.license, "AGPL-3")
        self.assertTrue(module.category_id)

    def test_10_tr_po_lists_the_new_labels(self):
        module_dir = Path(__file__).resolve().parents[1]
        po_path = module_dir / "i18n" / "tr.po"
        self.assertTrue(po_path.is_file())
        # Parse the PO entries so multi-line msgids and escapes are handled.
        entries = {}
        state = None
        pending_msgid = None
        for raw_line in po_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if line.startswith("msgid "):
                state = "msgid"
                pending_msgid = _po_unquote(line[6:])
            elif line.startswith("msgstr ") and pending_msgid is not None:
                state = "msgstr"
                entries[pending_msgid] = _po_unquote(line[7:])
                pending_msgid = None
            elif line.startswith('"'):
                value = _po_unquote(line)
                if state == "msgid":
                    pending_msgid += value
                elif state == "msgstr" and entries:
                    last = list(entries)[-1]
                    entries[last] += value
        for msgid in (
            "WIP Accounting",
            "Manufacturing WIP Accounts",
            "Inventory Valuation",
            "Valued Stock Locations",
            "Product Category Valuation",
            "Valued Locations",
            "Product Categories",
            "Post WIP Accounting Entry",
            "Complete MRP Accountant",
        ):
            self.assertIn(msgid, entries, f"missing tr.po msgid: {msgid}")
            self.assertTrue(entries[msgid].strip(), f"empty translation for: {msgid}")


@tagged("post_install", "-at_install")
class TestMrpAccountantMenuAccess(TransactionCase):
    def test_01_menu_groups(self):
        menu = self.env.ref("complete_mrp_accountant.menu_mrp_wip_accounting")
        self.assertEqual(
            menu.group_ids,
            self.env.ref("account.group_account_manager"),
        )
