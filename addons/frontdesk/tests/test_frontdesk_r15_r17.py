# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from pathlib import Path

from lxml import etree
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFrontdeskR15R17(TransactionCase):
    """R15 station form wording/settings, R16 kiosk privacy pre-wrap, R17 demo station."""

    def _form_arch(self):
        view = self.env.ref("frontdesk.complete_frontdesk_station_form")
        arch = self.env["frontdesk.frontdesk"].get_view(view_id=view.id, view_type="form")["arch"]
        return etree.fromstring(arch)

    def test_r15_station_form_wording_and_settings(self):
        # Model label for the visitor-company field is Visitor Company
        fields_info = self.env["frontdesk.frontdesk"].fields_get(["ask_company", "notify_email"])
        self.assertEqual(fields_info["ask_company"]["string"], "Visitor Company")
        self.assertEqual(fields_info["notify_email"]["string"], "Notify by Email")

        arch = self._form_arch()
        # The station form explicitly labels the visitor-company field Company
        company_labels = arch.xpath("//label[@for='ask_company']/@string")
        self.assertEqual(company_labels, ["Company"])
        # Notify by Email shows its own field label (no explicit label override)
        notify_labels = arch.xpath("//label[@for='notify_email']/@string")
        self.assertNotIn("Notify by email", notify_labels)
        # Responsible users help text describes the Discuss notice on every check-in
        helps = arch.xpath("//field[@name='responsible_ids']/@help")
        self.assertTrue(helps)
        self.assertIn("check-in", helps[0])
        self.assertIn("host", helps[0].lower())
        responsible_field = self.env["frontdesk.frontdesk"]._fields["responsible_ids"]
        self.assertTrue(responsible_field.required)

    def test_r16_kiosk_privacy_notice_preserves_line_breaks(self):
        kiosk_xml = Path(__file__).resolve().parents[1] / "static/src/kiosk/frontdesk_kiosk_app.xml"
        text = kiosk_xml.read_text(encoding="utf-8")
        self.assertIn("o_frontdesk_prewrap", text)
        kiosk_scss = (Path(__file__).resolve().parents[1] / "static/src/kiosk/frontdesk_kiosk.scss")
        self.assertIn("white-space: pre-wrap", kiosk_scss.read_text(encoding="utf-8"))
        arch = etree.fromstring(text.encode())
        paragraphs = arch.xpath(
            "//p[contains(concat(' ', normalize-space(@class), ' '), ' o_frontdesk_prewrap ')]"
        )
        self.assertEqual(len(paragraphs), 1)
        self.assertIn("privacy_notice_details", paragraphs[0].get("t-out", ""))

    def test_r17_demo_station_values(self):
        demo_xml = Path(__file__).resolve().parents[1] / "demo/frontdesk_demo.xml"
        root = etree.fromstring(demo_xml.read_text(encoding="utf-8").encode())
        station = root.xpath("//record[@id='demo_station_main_reception']")[0]
        fields = {f.get("name"): f for f in station.findall("field")}
        host_ids = fields["host_ids"].get("eval", "")
        self.assertEqual(host_ids.count("hr.employee_"), 3)
        self.assertEqual(fields["auto_checkout_hours"].text, "1.0")
        notice = (fields["privacy_notice"].text or "").strip()
        self.assertTrue(notice)
        details = (fields["privacy_notice_details"].text or "").strip()
        self.assertIn("\n\n", details)
        # When demo data is loaded, verify the live station carries the same values
        demo = self.env.ref("frontdesk.demo_station_main_reception", raise_if_not_found=False)
        if demo:
            self.assertEqual(len(demo.host_ids), 3)
            self.assertEqual(demo.auto_checkout_hours, 1.0)
            self.assertIn("\n\n", demo.privacy_notice_details or "")
