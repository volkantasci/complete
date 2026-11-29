# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_account_ocr vendor bill OCR, Turkish VKN/KDV matching, and batch wizard."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes


def _mock_response(payload: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    return resp


@tagged("post_install", "-at_install")
class TestCompleteAccountOcr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_str("complete_ai_gateway.webhook_base_url", "http://odoo.local:8069")

        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Marmara Bilişim Ltd. Şti.",
                "vat": "1234567890",
            }
        )
        cls.tax_20 = cls.env["account.tax"].search(
            [
                ("company_id", "=", cls.env.company.id),
                ("type_tax_use", "=", "purchase"),
                ("amount_type", "=", "percent"),
                ("amount", "=", 20.0),
            ],
            limit=1,
        )
        if not cls.tax_20:
            cls.tax_20 = cls.env["account.tax"].create(
                {
                    "name": "KDV %20 Alış",
                    "type_tax_use": "purchase",
                    "amount_type": "percent",
                    "amount": 20.0,
                    "company_id": cls.env.company.id,
                }
            )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Bulut Sunucu Hizmeti",
                "default_code": "CLD-001",
                "type": "service",
            }
        )

    def test_01_turkish_vendor_bill_ocr_full_flow(self):
        bill = self.env["account.move"].create({"move_type": "in_invoice"})
        self.env["ir.attachment"].create(
            {
                "name": "marmara_fatura.pdf",
                "res_model": "account.move",
                "res_id": bill.id,
                "mimetype": "application/pdf",
                "raw": BinaryBytes(b"%PDF-1.4\nTurkish Vendor Bill", filename="marmara_fatura.pdf"),
            }
        )

        # 1. Digitize submits PDF to /api/extract/invoice/2/parse
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {"status": "success", "document_token": "inv-tok-001"},
                }
            ),
        ) as mock_post:
            jobs = bill.action_ocr_digitize()

        self.assertEqual(len(jobs), 1)
        self.assertEqual(bill.ocr_state, "processing")
        self.assertEqual(jobs.document_token, "inv-tok-001")
        self.assertIn("/api/extract/invoice/2/parse", mock_post.call_args.args[0])

        # 2. Webhook triggers result fetch and populates Turkish bill fields + KDV %20
        ocr_payload = {
            "supplier": {"selected_value": {"content": "Marmara Bilişim Ltd. Şti."}},
            "invoice_id": {"selected_value": {"content": "MRM2026000000042"}},
            "date": {"selected_value": {"content": "2026-11-15"}},
            "due_date": {"selected_value": {"content": "2026-12-15"}},
            "currency": {"selected_value": {"content": "TRY"}},
            "VAT_Number": {"selected_value": {"content": "TR1234567890"}},
            "payment_ref": {"selected_value": {"content": "MRM-2026-42"}},
            "subtotal": {"selected_value": {"content": 1000.0}},
            "total_tax_amount": {"selected_value": {"content": 200.0}},
            "total": {"selected_value": {"content": 1200.0}},
            "invoice_lines": [
                {
                    "description": "Aylık Bulut Sunucu",
                    "product_code": "CLD-001",
                    "quantity": 2.0,
                    "unit_price": 500.0,
                    "discount": 0.0,
                    "taxes": [20.0],
                    "subtotal": 1000.0,
                    "total": 1200.0,
                }
            ],
            "full_text_annotation": "MARMARA BİLİŞİM FATURA NO MRM2026000000042",
            "extraction": {"supplier": {"name": "Marmara Bilişim Ltd. Şti.", "vat": "1234567890"}},
        }
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(
                    {
                        "jsonrpc": "2.0",
                        "id": "2",
                        "result": {"status": "success", "results": [ocr_payload]},
                    }
                ),
                _mock_response({"jsonrpc": "2.0", "id": "3", "result": {"status": "success"}}),
            ],
        ):
            code, body = self.env["complete.ocr.job"].handle_webhook_token("inv-tok-001")

        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "done")
        self.assertEqual(bill.ocr_state, "done")
        self.assertEqual(bill.partner_id, self.vendor)
        self.assertEqual(bill.ref, "MRM2026000000042")
        self.assertEqual(str(bill.invoice_date), "2026-11-15")
        self.assertEqual(bill.payment_reference, "MRM-2026-42")
        self.assertEqual(len(bill.invoice_line_ids), 1)
        line = bill.invoice_line_ids[0]
        self.assertEqual(line.product_id, self.product)
        self.assertEqual(line.quantity, 2.0)
        self.assertEqual(line.price_unit, 500.0)
        self.assertIn(self.tax_20, line.tax_ids)
        self.assertAlmostEqual(bill.amount_total, 1200.0, places=2)

    def test_02_posted_bill_cannot_be_redigitized(self):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.vendor.id,
                "invoice_date": "2026-11-10",
                "invoice_line_ids": [
                    (0, 0, {"name": "Service", "quantity": 1.0, "price_unit": 100.0})
                ],
            }
        )
        bill.action_post()
        with self.assertRaises(UserError):
            bill.action_ocr_digitize()

    def test_03_batch_upload_wizard_creates_and_dispatches_bills(self):
        att1 = self.env["ir.attachment"].create(
            {
                "name": "bill1.pdf",
                "mimetype": "application/pdf",
                "raw": BinaryBytes(b"%PDF-1.4\nBill 1", filename="bill1.pdf"),
            }
        )
        att2 = self.env["ir.attachment"].create(
            {
                "name": "bill2.pdf",
                "mimetype": "application/pdf",
                "raw": BinaryBytes(b"%PDF-1.4\nBill 2", filename="bill2.pdf"),
            }
        )
        wizard = self.env["complete.account.ocr.upload.wizard"].create(
            {
                "move_type": "in_invoice",
                "attachment_ids": [(6, 0, [att1.id, att2.id])],
                "auto_digitize": True,
            }
        )
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(
                    {
                        "jsonrpc": "2.0",
                        "id": "1",
                        "result": {"status": "success", "document_token": "b1"},
                    }
                ),
                _mock_response(
                    {
                        "jsonrpc": "2.0",
                        "id": "2",
                        "result": {"status": "success", "document_token": "b2"},
                    }
                ),
            ],
        ):
            action = wizard.action_upload_and_digitize()

        self.assertEqual(action["res_model"], "account.move")
        self.assertEqual(action["view_mode"], "list,form")
        created_ids = action["domain"][0][2]
        self.assertEqual(len(created_ids), 2)
        created_moves = self.env["account.move"].browse(created_ids)
        self.assertTrue(all(m.ocr_state == "processing" for m in created_moves))

    def test_04_partner_matched_by_iban_sanitized_account_number(self):
        iban_partner = self.env["res.partner"].create({"name": "IBAN Matched Tedarikci A.S."})
        self.env["res.partner.bank"].create(
            {
                "account_number": "TR64 0006 2000 0000 1234 5678 90",
                "partner_id": iban_partner.id,
            }
        )
        bill = self.env["account.move"].create({"move_type": "in_invoice"})
        matched = bill._ocr_match_partner(
            vat_raw="9999999999",
            iban_raw="TR640006200000001234567890",
            name_raw="Unrelated Label",
        )
        self.assertEqual(matched, iban_partner)
