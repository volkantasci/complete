# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_hr_expense_ocr receipt digitization."""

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
class TestCompleteHrExpenseOcr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_str("complete_ai_gateway.webhook_base_url", "http://odoo.local:8069")

        cls.employee = cls.env["hr.employee"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.employee:
            cls.employee = cls.env["hr.employee"].create(
                {"name": "Ayşe Yılmaz", "company_id": cls.env.company.id}
            )
        cls.meal_product = cls.env["product.product"].create(
            {
                "name": "Meals & Catering",
                "can_be_expensed": True,
                "type": "service",
                "standard_price": 0.0,
            }
        )
        cls.tax_10 = cls.env["account.tax"].search(
            [
                ("company_id", "=", cls.env.company.id),
                ("type_tax_use", "=", "purchase"),
                ("amount_type", "=", "percent"),
                ("amount", "=", 10.0),
            ],
            limit=1,
        )
        if not cls.tax_10:
            cls.tax_10 = cls.env["account.tax"].create(
                {
                    "name": "KDV %10 Alış",
                    "type_tax_use": "purchase",
                    "amount_type": "percent",
                    "amount": 10.0,
                    "company_id": cls.env.company.id,
                }
            )

    def _new_draft_expense(self, title: str, amount: float = 1.0):
        vals = {
            "name": title,
            "employee_id": self.employee.id,
            "product_id": self.meal_product.id,
            "total_amount_currency": amount,
        }
        return self.env["hr.expense"].create(vals)

    def test_01_expense_receipt_ocr_populates_draft_expense(self):
        expense = self._new_draft_expense("New Receipt")
        self.env["ir.attachment"].create(
            {
                "name": "lokanta_fis.jpg",
                "res_model": "hr.expense",
                "res_id": expense.id,
                "mimetype": "image/jpeg",
                "raw": BinaryBytes(b"\xff\xd8\xff\xe0ReceiptJPG", filename="lokanta_fis.jpg"),
            }
        )

        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {"status": "success", "document_token": "exp-tok-001"},
                }
            ),
        ) as mock_post:
            expense.action_ocr_digitize()

        self.assertIn("/api/extract/expense/2/parse", mock_post.call_args.args[0])
        self.assertEqual(expense.ocr_state, "processing")

        ocr_result = {
            "description": {"selected_value": {"content": "Müşteri Öğle Yemeği"}},
            "date": {"selected_value": {"content": "2026-11-18"}},
            "total": {"selected_value": {"content": 660.0}},
            "subtotal": {"selected_value": {"content": 600.0}},
            "tax_amount": {"selected_value": {"content": 60.0}},
            "tax_rate": {"selected_value": {"content": 10.0}},
            "currency": {"selected_value": {"content": "TRY"}},
            "supplier": {"selected_value": {"content": "Boğaz Lokantası"}},
            "VAT_Number": {"selected_value": {"content": ""}},
            "category": {"selected_value": {"content": "meals"}},
            "payment_method": {"selected_value": {"content": "credit_card"}},
            "receipt_number": {"selected_value": {"content": "FIS-00412"}},
            "full_text_annotation": "BOĞAZ LOKANTASI TOPLAM 660,00 TL KDV %10",
            "extraction": {},
        }
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(
                    {
                        "jsonrpc": "2.0",
                        "id": "2",
                        "result": {"status": "success", "results": [ocr_result]},
                    }
                ),
                _mock_response({"jsonrpc": "2.0", "id": "3", "result": {"status": "success"}}),
            ],
        ):
            expense.action_ocr_refresh()

        self.assertEqual(expense.ocr_state, "done")
        self.assertEqual(expense.name, "Müşteri Öğle Yemeği")
        self.assertEqual(str(expense.date), "2026-11-18")
        self.assertAlmostEqual(expense.total_amount_currency, 660.0, places=2)
        self.assertIn(self.tax_10, expense.tax_ids)
        self.assertIn("FIS-00412", expense.description or "")

    def test_02_vendor_vkn_and_category_matching(self):
        vendor = self.env["res.partner"].create(
            {"name": "Anadolu Akaryakıt A.Ş.", "vat": "9876543217"}
        )
        fuel_product = self.env["product.product"].create(
            {
                "name": "Yakıt Gideri (Fuel)",
                "can_be_expensed": True,
                "type": "service",
                "standard_price": 0.0,
            }
        )
        expense = self._new_draft_expense("Pending Receipt")
        expense._ocr_apply_result(
            {
                "description": {"selected_value": {"content": "Araç Yakıt Alımı"}},
                "date": {"selected_value": {"content": "2026-11-20"}},
                "total": {"selected_value": {"content": 2400.0}},
                "currency": {"selected_value": {"content": "TL"}},
                "supplier": {"selected_value": {"content": "Anadolu Akaryakıt"}},
                "VAT_Number": {"selected_value": {"content": "TR9876543217"}},
                "category": {"selected_value": {"content": "fuel"}},
                "receipt_number": {"selected_value": {"content": "YKT-882"}},
            }
        )
        self.assertEqual(expense.vendor_id, vendor)
        self.assertEqual(expense.product_id, fuel_product)
        self.assertAlmostEqual(expense.total_amount_currency, 2400.0, places=2)
        self.assertIn("YKT-882", expense.description or "")

    def test_03_missing_attachment_and_non_draft_guard(self):
        expense = self._new_draft_expense("No File Expense", amount=150.0)
        with self.assertRaises(UserError):
            expense.action_ocr_digitize()

        # Applying OCR to a non-draft expense does not overwrite amount
        expense.write({"state": "submitted"})
        expense._ocr_apply_result(
            {
                "description": {"selected_value": {"content": "Should Not Overwrite"}},
                "total": {"selected_value": {"content": 9999.0}},
            }
        )
        self.assertEqual(expense.name, "No File Expense")
        self.assertAlmostEqual(expense.total_amount_currency, 150.0, places=2)
