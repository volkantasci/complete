# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDataMergeStockAccount(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rule = cls.env["data_merge.model"].create(
            {
                "name": "ZX Stock Products",
                "res_model_id": cls.env["ir.model"]._get("product.product").id,
                "rule_ids": [
                    (
                        0,
                        0,
                        {
                            "field_id": cls.env["ir.model.fields"]
                            .search(
                                [("model", "=", "product.product"), ("name", "=", "default_code")],
                                limit=1,
                            )
                            .id,
                            "match_mode": "exact",
                        },
                    )
                ],
            }
        )
        cls.categ_a = cls.env["product.category"].create({"name": "ZX Cat A"})
        cls.categ_b = cls.env["product.category"].create({"name": "ZX Cat B"})

    def _make_pair(self, code, categ_a=None, categ_b=None):
        Product = self.env["product.product"]
        p1 = Product.create(
            {
                "name": "ZX Stock Product A",
                "default_code": code,
                "is_storable": True,
                "categ_id": (categ_a or self.categ_a).id,
                "standard_price": 10.0,
            }
        )
        p2 = Product.create(
            {
                "name": "ZX Stock Product B",
                "default_code": code,
                "is_storable": True,
                "categ_id": (categ_b or self.categ_a).id,
                "standard_price": 12.0,
            }
        )
        self.rule.write({"domain": f"[('id', 'in', {[p1.id, p2.id]})]"})
        self.rule.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", self.rule.id)])
        return p1, p2, grp

    def test_auto_install_and_warning_across_categories(self):
        mod = self.env["ir.module.module"].sudo().search(
            [("name", "=", "data_merge_stock_account")], limit=1
        )
        self.assertEqual(mod.state, "installed")
        p1, p2, grp = self._make_pair("ZX-STK-001", self.categ_a, self.categ_b)
        self.assertTrue(grp)
        warning = grp._dm_stock_account_valuation_warning()
        self.assertTrue(warning)
        self.assertIn("inventory valuation", warning)
        with self.assertRaises(UserError):
            grp.merge_records()
        # The products are still both present after the blocked merge.
        self.assertTrue(
            p1.with_context(active_test=False).exists()
            and p2.with_context(active_test=False).exists()
        )
        outcome = grp.with_context(dm_stock_account_confirmed=True).merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        # Product duplicates follow the engine removal mode: the source is archived, not deleted.
        both = (p1 | p2).with_context(active_test=False).exists()
        self.assertEqual(len(both), 2)
        self.assertEqual(len(both.filtered("active")), 1)
        self.assertFalse(grp.exists())

    def test_merge_same_category_without_stock_is_not_blocked(self):
        p1, p2, grp = self._make_pair("ZX-STK-002")
        self.assertFalse(grp._dm_stock_account_valuation_warning())
        outcome = grp.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        both = (p1 | p2).with_context(active_test=False).exists()
        self.assertEqual(len(both), 2)
        self.assertEqual(len(both.filtered("active")), 1)

    def test_non_product_duplicates_are_not_blocked(self):
        Partner = self.env["res.partner"]
        rule = self.env["data_merge.model"].create(
            {
                "name": "ZX Partner Rule",
                "res_model_id": self.env["ir.model"]._get("res.partner").id,
                "rule_ids": [
                    (
                        0,
                        0,
                        {
                            "field_id": self.env["ir.model.fields"]
                            .search(
                                [("model", "=", "res.partner"), ("name", "=", "email")],
                                limit=1,
                            )
                            .id,
                            "match_mode": "exact",
                        },
                    )
                ],
            }
        )
        a = Partner.create({"name": "ZX SA Partner A", "email": "zx-sa@example.test"})
        b = Partner.create({"name": "ZX SA Partner B", "email": "zx-sa@example.test"})
        rule.write({"domain": f"[('id', 'in', {[a.id, b.id]})]"})
        rule.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", rule.id)])
        self.assertTrue(grp)
        self.assertFalse(grp._dm_stock_account_valuation_warning())
        outcome = grp.with_context(dm_stock_account_confirmed=True).merge_records()
        self.assertEqual(outcome["records_merged"], 1)

    def test_batch_merge_multiple_records_is_guarded(self):
        p1, p2, grp = self._make_pair("ZX-STK-003", self.categ_a, self.categ_b)
        rows = grp.record_ids.filtered(lambda r: not r.is_discarded)
        grouping = {grp.id: rows.ids}
        with self.assertRaises(UserError):
            self.env["data_merge.group"].merge_multiple_records(grouping)
        self.assertTrue(p1.exists() and p2.exists())
        outcome = self.env["data_merge.group"].with_context(
            dm_stock_account_confirmed=True
        ).merge_multiple_records(grouping)
        self.assertEqual(outcome["records_merged"], 1)

    def test_auto_merge_context_does_not_raise(self):
        p1, p2, grp = self._make_pair("ZX-STK-004", self.categ_a, self.categ_b)
        outcome = grp.with_context(automatic_merge=True).merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        # Archive removal mode keeps the source row inactive but drops it from the default search.
        both = (p1 | p2).with_context(active_test=False).exists()
        self.assertEqual(len(both), 2)
        self.assertEqual(len(both.filtered("active")), 1)

    def test_warning_when_product_has_stock_on_hand(self):
        Product = self.env["product.product"]
        p1 = Product.create(
            {
                "name": "ZX Stock On Hand A",
                "default_code": "ZX-STK-005",
                "is_storable": True,
                "categ_id": self.categ_a.id,
                "standard_price": 5.0,
            }
        )
        p2 = Product.create(
            {
                "name": "ZX Stock On Hand B",
                "default_code": "ZX-STK-005",
                "is_storable": True,
                "categ_id": self.categ_a.id,
                "standard_price": 5.0,
            }
        )
        stock_loc = self.env["stock.location"].search(
            [("usage", "=", "internal"), ("company_id", "in", [False, self.env.company.id])],
            limit=1,
        )
        self.env["stock.quant"].sudo()._update_available_quantity(
            p1, stock_loc, 3.0
        )
        self.rule.write({"domain": f"[('id', 'in', {[p1.id, p2.id]})]"})
        self.rule.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", self.rule.id)])
        self.assertTrue(grp._dm_stock_account_valuation_warning())
        with self.assertRaises(UserError):
            grp.merge_records()
        outcome = grp.with_context(dm_stock_account_confirmed=True).merge_records()
        self.assertEqual(outcome["records_merged"], 1)
