# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestPurchaseQualityControl(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.team = cls.env["quality.alert.team"].create({"name": "Supplier QA Team"})
        cls.tt_pf = cls.env.ref("quality.test_type_passfail")
        cls.vendor = cls.env["res.partner"].create({"name": "Foundry Supplies"})
        cls.vendor_empty = cls.env["res.partner"].create({"name": "Unchecked Supplier"})
        cls.product = cls.env["product.product"].create(
            {"name": "Cast Housing", "is_storable": True}
        )
        cls.po = cls.env["purchase.order"].create(
            {
                "partner_id": cls.vendor.id,
                "order_line": [
                    Command.create(
                        {"product_id": cls.product.id, "product_qty": 5.0, "price_unit": 25.0}
                    )
                ],
            }
        )
        cls.po_empty = cls.env["purchase.order"].create(
            {
                "partner_id": cls.vendor_empty.id,
                "order_line": [
                    Command.create(
                        {"product_id": cls.product.id, "product_qty": 1.0, "price_unit": 10.0}
                    )
                ],
            }
        )
        cls.qa_user = new_test_user(
            cls.env,
            login="pqc_quality_user",
            groups="base.group_user,purchase.group_purchase_user,quality.group_quality_user",
        )
        cls.purchase_user = new_test_user(
            cls.env,
            login="pqc_purchase_user",
            groups="base.group_user,purchase.group_purchase_user",
        )

    def _add_checks(self, vendor, states):
        for state in states:
            self.env["quality.check"].create(
                {
                    "partner_id": vendor.id,
                    "product_id": self.product.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                    "quality_state": state,
                }
            )
        vendor.invalidate_recordset(["quality_check_count", "quality_rate"])

    def test_quality_rate_and_count_are_computed_from_vendor_checks(self):
        self.assertEqual(self.po.quality_check_count, 0)
        self.assertEqual(self.po.quality_rate, 0.0)
        # Pending checks do not count towards the vendor quality rate.
        self._add_checks(self.vendor, ["none"])
        self.po.invalidate_recordset(["quality_check_count", "quality_rate"])
        self.assertEqual(self.po.quality_check_count, 0)

        self._add_checks(self.vendor, ["pass", "pass", "pass", "pass", "fail"])
        self.po.invalidate_recordset(["quality_check_count", "quality_rate"])
        self.assertEqual(self.po.quality_check_count, 5)
        self.assertAlmostEqual(self.po.quality_rate, 80.0, places=1)
        self.assertEqual(self.po.quality_rate, self.vendor.quality_rate)
        # An unrelated vendor stays at zero.
        self.po_empty.invalidate_recordset(["quality_check_count", "quality_rate"])
        self.assertEqual(self.po_empty.quality_check_count, 0)
        self.assertEqual(self.po_empty.quality_rate, 0.0)

    def test_see_quality_rate_action_targets_vendor_checks(self):
        action = self.po.action_see_quality_rate()
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_model"], "quality.check")
        self.assertEqual(action["domain"], [("partner_id", "=", self.vendor.id)])
        self.assertEqual(action["context"]["default_partner_id"], self.vendor.id)
        self.assertIn(self.vendor.name, action["name"])
        # The purchase order smart button resolves to the same vendor checks.
        self.assertEqual(
            self.po_empty.action_see_quality_rate()["domain"],
            [("partner_id", "=", self.vendor_empty.id)],
        )

    def test_form_smart_button_visibility_and_zero_state(self):
        arch = self.po.with_user(self.qa_user).get_view(view_type="form")["arch"]
        button = re.search(r"<button[^>]*action_see_quality_rate[^>]*>", arch)
        self.assertIsNotNone(button)
        self.assertIn('invisible="quality_check_count == 0"', button.group(0))
        self.assertIn('icon="check"', button.group(0))
        self.assertIn("Quality Rate", arch)
        for name in ("quality_check_count", "quality_rate"):
            field = re.search(rf'<field[^>]*name="{name}"[^>]*>', arch)
            self.assertIsNotNone(field, name)
            self.assertIn("nolabel" if name == "quality_rate" else "invisible", field.group(0))

        # A purchase-only user has neither the fields nor the button rendered.
        arch_no_quality = self.po.with_user(self.purchase_user).get_view(view_type="form")[
            "arch"
        ]
        self.assertNotIn("action_see_quality_rate", arch_no_quality)
        self.assertNotIn("quality_check_count", arch_no_quality)
        self.assertNotIn("quality_rate", arch_no_quality)

        # Direct field reads are refused for the purchase-only user.
        with self.assertRaises(AccessError):
            self.po.with_user(self.purchase_user).read(["quality_rate"])
        with self.assertRaises(AccessError):
            self.po.with_user(self.purchase_user).read(["quality_check_count"])
        # The quality user can read both.
        values = self.po.with_user(self.qa_user).read(["quality_check_count", "quality_rate"])[0]
        self.assertEqual(values["quality_check_count"], 0)
        self.assertEqual(values["quality_rate"], 0.0)
