# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.modules.module import get_manifest
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import file_open


@tagged("post_install", "-at_install")
class TestPurchaseMrpWorkorderQuality(TransactionCase):
    def test_manifest_declares_only_demo_traceability_fixture(self):
        manifest = get_manifest("purchase_mrp_workorder_quality")
        self.assertTrue(manifest["auto_install"])
        self.assertFalse(manifest["application"])
        self.assertEqual(
            set(manifest["depends"]),
            {"purchase_stock", "quality_mrp_workorder", "purchase_mrp"},
        )
        # No runtime data/models/views: this module only ships a demo fixture file.
        self.assertEqual(manifest.get("data"), [])
        self.assertEqual(manifest.get("assets"), {})
        for key in ("models", "views", "security"):
            self.assertNotIn(key, manifest, key)
        self.assertEqual(
            manifest["demo"], ["data/purchase_mrp_workorder_quality_demo.xml"]
        )
        # No runtime models/views/actions/menus are registered by the module.
        runtime_xmlids = self.env["ir.model.data"].search(
            [
                ("module", "=", "purchase_mrp_workorder_quality"),
                (
                    "model",
                    "in",
                    (
                        "ir.model",
                        "ir.model.fields",
                        "ir.ui.view",
                        "ir.actions.act_window",
                        "ir.ui.menu",
                        "ir.rule",
                    ),
                ),
            ]
        )
        self.assertFalse(runtime_xmlids)
        # The only XML id shipped is the demo product fixture.
        all_xmlids = self.env["ir.model.data"].search(
            [("module", "=", "purchase_mrp_workorder_quality")]
        )
        if all_xmlids:
            self.assertEqual(set(all_xmlids.mapped("model")), {"product.product"})
        mod = self.env["ir.module.module"].search(
            [("name", "=", "purchase_mrp_workorder_quality")], limit=1
        )
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.application)

    def test_demo_fixture_links_lot_tracked_component_for_traceability(self):
        from odoo.tools import file_open
        from odoo.tools.convert import convert_xml_import

        fixture = self.env.ref(
            "purchase_mrp_workorder_quality.demo_traceability_component_product",
            raise_if_not_found=False,
        )
        # On a database without demo data the fixture record is absent until its demo
        # file is loaded; load it here with the same loader the install uses.
        if not fixture:
            demo_path = (
                "purchase_mrp_workorder_quality/data/"
                "purchase_mrp_workorder_quality_demo.xml"
            )
            with file_open(demo_path) as fh:
                convert_xml_import(self.env, "purchase_mrp_workorder_quality", fh.name)
            fixture = self.env.ref(
                "purchase_mrp_workorder_quality.demo_traceability_component_product"
            )
        self.assertTrue(fixture.exists())
        demo_data = self.env["ir.model.data"].search(
            [
                ("module", "=", "purchase_mrp_workorder_quality"),
                ("name", "=", "demo_traceability_component_product"),
            ],
            limit=1,
        )
        self.assertTrue(demo_data.noupdate)
        product = fixture
        self.assertEqual(product.name, "Calibrated Alloy Shaft")
        self.assertEqual(product.type, "consu")
        self.assertTrue(product.is_storable)
        self.assertEqual(product.tracking, "lot")
        # The fixture is a real product usable by purchase/manufacturing/quality records.
        purchase_order = self.env["purchase.order"].create(
            {
                "partner_id": self.env["res.partner"].create({"name": "Fixture Vendor"}).id,
                "order_line": [
                    (0, 0, {"product_id": product.id, "product_qty": 1.0, "price_unit": 5.0})
                ],
            }
        )
        self.assertIn(product, purchase_order.order_line.product_id)
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_qty": 1.0,
            }
        )
        self.assertEqual(bom.product_tmpl_id, product.product_tmpl_id)

    def test_demo_xml_is_valid_and_noupdate(self):
        manifest = get_manifest("purchase_mrp_workorder_quality")
        self.assertEqual(manifest["demo"], ["data/purchase_mrp_workorder_quality_demo.xml"])
        demo_path = "purchase_mrp_workorder_quality/data/purchase_mrp_workorder_quality_demo.xml"
        with file_open(demo_path) as fh:
            content = fh.read()
        self.assertIn('noupdate="1"', content)
        self.assertIn('id="demo_traceability_component_product"', content)
        self.assertIn('model="product.product"', content)
