# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.addons.product_unspsc.hooks import post_init_hook, uninstall_hook
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestProductUnspsc(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Code = cls.env["product.unspsc.code"].sudo()
        cls.product_code = cls.Code.search(
            [("code", "=", "26100000"), ("applies_to", "=", "product")],
            limit=1,
        )
        cls.uom_code = cls.Code.search(
            [("code", "=", "KGM"), ("applies_to", "=", "uom")],
            limit=1,
        )

    def test_seeded_codes_and_display_names(self):
        self.assertTrue(self.product_code)
        self.assertEqual(self.product_code.display_name, "26100000 Power sources")
        self.assertTrue(self.uom_code)
        self.assertEqual(self.uom_code.display_name, "KGM Kilogram")
        self.assertTrue(
            self.Code.search(
                [("code", "=", "01010101"), ("applies_to", "=", "product")],
                limit=1,
            )
        )
        self.assertTrue(
            self.Code.search(
                [("code", "=", "10101501"), ("applies_to", "=", "product")],
                limit=1,
            )
        )
        self.assertGreater(self.Code.search_count([("applies_to", "=", "product")]), 100)
        self.assertGreater(self.Code.search_count([("applies_to", "=", "uom")]), 10)

    def test_search_by_code_prefix_and_name_substring(self):
        by_code = self.Code.search(
            [
                ("applies_to", "=", "product"),
                ("display_name", "ilike", "101015"),
            ]
        )
        self.assertIn("10101501", by_code.mapped("code"))
        by_name = self.Code.search(
            [
                ("applies_to", "=", "product"),
                ("display_name", "ilike", "Live animals"),
            ]
        )
        self.assertIn("10100000", by_name.mapped("code"))
        uom_by_name = self.Code.search(
            [("applies_to", "=", "uom"), ("display_name", "ilike", "Kilogram")]
        )
        self.assertIn("KGM", uom_by_name.mapped("code"))
        product_results = self.env["product.unspsc.code"].name_search(
            "101015", domain=[("applies_to", "=", "product")]
        )
        self.assertTrue(product_results)
        uom_results = self.env["product.unspsc.code"].name_search(
            "Kilogram", domain=[("applies_to", "=", "uom")]
        )
        self.assertIn((self.uom_code.id, self.uom_code.display_name), uom_results)

    def test_product_and_uom_assignments_and_default_mapping(self):
        product = self.env["product.product"].create({"name": "UNSPSC Test Product"})
        product.unspsc_code_id = self.product_code
        self.assertEqual(product.unspsc_code_id, self.product_code)
        self.assertEqual(product.product_tmpl_id.unspsc_code_id, self.product_code)
        for xmlid, code in (
            ("uom.product_uom_kgm", "KGM"),
            ("uom.product_uom_unit", "C62"),
            ("uom.product_uom_litre", "LTR"),
        ):
            uom = self.env.ref(xmlid)
            self.assertEqual(uom.unspsc_code_id.code, code)

    def test_views_registered(self):
        for xmlid in (
            "product_unspsc.product_template_unspsc",
            "product_unspsc.uom_uom_view_form",
            "product_unspsc.view_product_uom_categ_tree_unspsc",
            "product_unspsc.view_product_uom_categ_search_unspsc",
            "product_unspsc.view_product_unspsc_code_form",
        ):
            self.assertTrue(self.env.ref(xmlid))
        list_arch = self.env.ref(
            "product_unspsc.view_product_uom_categ_tree_unspsc"
        ).arch
        self.assertIn("name=\"code\"", list_arch)
        self.assertIn("name=\"name\"", list_arch)

    def test_internal_user_read_only_and_manager_write(self):
        user = new_test_user(self.env, login="unspsc_readonly", groups="base.group_user")
        record = self.Code.with_user(user).search(
            [("code", "=", "26100000"), ("applies_to", "=", "product")],
            limit=1,
        )
        self.assertTrue(record)
        self.assertEqual(record.with_user(user).code, "26100000")
        with self.assertRaises(AccessError):
            self.Code.with_user(user).create(
                {"code": "99999990", "name": "Denied", "applies_to": "product"}
            )
        manager = new_test_user(
            self.env,
            login="unspsc_manager",
            groups="base.group_user,account.group_account_manager",
        )
        created = self.Code.with_user(manager).create(
            {"code": "99999991", "name": "Manager Code", "applies_to": "product"}
        )
        self.assertTrue(created.exists())

    def test_post_init_hook_is_idempotent(self):
        before = self.Code.search_count([])
        post_init_hook(self.env)
        self.assertEqual(self.Code.search_count([]), before)

    def test_uninstall_hook_clears_references_and_seeded_rows(self):
        product = self.env["product.product"].create({"name": "Hook Product"})
        product.unspsc_code_id = self.product_code
        uom = self.env.ref("uom.product_uom_kgm")
        uom.unspsc_code_id = self.uom_code
        custom = self.Code.create(
            {"code": "99999992", "name": "User Code", "applies_to": "product"}
        )
        product_id = product.id
        custom_id = custom.id
        uninstall_hook(self.env)
        product = self.env["product.product"].browse(product_id)
        uom = self.env.ref("uom.product_uom_kgm")
        self.assertTrue(product.exists())
        self.assertFalse(product.unspsc_code_id)
        self.assertFalse(uom.unspsc_code_id)
        self.assertFalse(
            self.Code.search(
                [("code", "=", "26100000"), ("applies_to", "=", "product")]
            )
        )
        self.assertTrue(self.Code.browse(custom_id).exists())
