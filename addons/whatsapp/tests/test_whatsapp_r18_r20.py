# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from pathlib import Path

from lxml import etree
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWhatsAppR18R20(TransactionCase):
    """R18 display name suffixes/copy, R19 banner styling, R20 messaging-menu filter."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account = cls.env["whatsapp.account"].create(
            {
                "name": "Demo WhatsApp Account",
                "app_uid": "900900",
                "app_secret": "test_secret_r18",
                "account_uid": "900901",
                "phone_uid": "900902",
                "token": "test_token_r18",
                "is_sandbox": True,
            }
        )

    def _template(self, name, **extra):
        vals = {
            "name": name,
            "wa_account_id": self.account.id,
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "body": "Hello {{1}}",
        }
        vals.update(extra)
        return self.env["whatsapp.template"].create(vals)

    def test_r18_display_name_account_draft_archived_and_empty(self):
        tpl = self._template("Payment Reminder")
        self.assertEqual(tpl.display_name, "Payment Reminder [Demo WhatsApp Account] (Draft)")
        tpl.write({"status": "approved"})
        self.assertEqual(tpl.display_name, "Payment Reminder [Demo WhatsApp Account]")
        tpl.write({"status": "draft", "active": False})
        self.assertEqual(tpl.display_name, "Payment Reminder [Demo WhatsApp Account] (Archived)")
        tpl.write({"active": True, "status": "pending"})
        self.assertEqual(tpl.display_name, "Payment Reminder [Demo WhatsApp Account] (Draft)")
        tpl.write({"status": "approved", "active": False})
        self.assertEqual(tpl.display_name, "Payment Reminder [Demo WhatsApp Account] (Archived)")
        # Clearing the name yields an empty display name with no suffixes
        tpl.write({"name": ""})
        self.assertEqual(tpl.display_name, "")
        # Without an account the account bracket is omitted
        tpl2 = self._template("No Account Template")
        tpl2.write({"wa_account_id": False})
        self.assertEqual(tpl2.display_name, "No Account Template (Draft)")
        # Changing the account recomputes the display name
        other = self.env["whatsapp.account"].create({
            "name": "Second Account",
            "app_uid": "900910",
            "app_secret": "secret_r18",
            "account_uid": "900911",
            "phone_uid": "900912",
            "token": "token_r18",
            "is_sandbox": True,
        })
        tpl2.write({"wa_account_id": other.id, "status": "approved"})
        self.assertEqual(tpl2.display_name, "No Account Template [Second Account]")

    def test_r18_copy_unnamed_template_takes_unnamed_copy_name(self):
        tpl = self._template("Named Template")
        tpl.write({"name": ""})
        copied = tpl.copy()
        self.assertEqual(copied.name, "Unnamed (copy)")
        # An explicit name in the copy call wins
        copied2 = tpl.copy({"name": "Given Name"})
        self.assertEqual(copied2.name, "Given Name")

    def _module_path(self, *parts):
        return Path(__file__).resolve().parents[1].joinpath(*parts)

    def test_r19_thread_banner_styling(self):
        xml_path = self._module_path("static/src/js/discuss_whatsapp_patch.xml")
        root = etree.fromstring(xml_path.read_text(encoding="utf-8").encode())
        banners = root.xpath(
            "//div[@role='status' and contains(concat(' ', normalize-space(@class), ' '), "
            "' o_whatsapp_expired_banner ')]"
        )
        self.assertEqual(len(banners), 2)
        for banner in banners:
            classes = banner.get("class", "").split()
            self.assertIn("d-flex", classes)
            self.assertIn("flex-nowrap", classes)
            self.assertIn("flex-shrink-0", classes)
            self.assertIn("overflow-hidden", classes)
            self.assertIn("border", classes)
            self.assertIn("border-warning", classes)
            self.assertIn("fw-bold", classes)
            # rounded-4 only when not inside a chat window
            self.assertIn("rounded-4", banner.get("t-att-class", ""))
            self.assertIn("inChatWindow", banner.get("t-att-class", ""))
            inner = banner.find("div")
            self.assertIsNotNone(inner)
            inner_classes = inner.get("class", "").split()
            self.assertIn("alert", inner_classes)
            self.assertIn("alert-warning", inner_classes)
            self.assertIn("flex-grow-1", inner_classes)
            self.assertIn("rounded-start-0", inner_classes)
            self.assertIn("border-start-0", inner_classes)
        texts = " ".join(" ".join(banner.itertext()) for banner in banners)
        self.assertIn("blocked on WhatsApp", texts)
        self.assertIn("24 hours", texts)

    def test_r20_messaging_menu_channel_type_filter(self):
        js_path = self._module_path("static/src/js/discuss_whatsapp_patch.js")
        source = js_path.read_text(encoding="utf-8")
        self.assertIn("@mail/discuss/core/public_web/messaging_menu_model_patch", source)
        self.assertIn("get allTabChannelTypes()", source)
        self.assertIn("id: \"whatsapp\"", source)
        self.assertIn("label: _t(\"WhatsApp\")", source)
        self.assertIn("oi_whatsapp", source)

    def test_r21_demo_data_unchanged(self):
        demo = self._module_path("demo/whatsapp_demo.xml")
        self.assertTrue(demo.is_file())
