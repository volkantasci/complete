# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Mocked tests for complete_bank_statement_ocr: gateway contract, statement/line creation,"
partner matching, balances, and error paths."""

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


def _parse_envelope(token: str = "bank-tok-001") -> dict:
    return {
        "jsonrpc": "2.0",
        "id": "1",
        "result": {"status": "success", "document_token": token},
    }


def _get_result_envelope(result: dict) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": "2",
        "result": {"status": "success", "results": [result]},
    }


def _selected(value):
    return {"selected_value": {"content": value}, "candidates": []}


BANK_OCR_RESULT = {
    "balance_start": _selected(1000.0),
    "balance_end": _selected(1750.0),
    "date": _selected("2026-12-01"),
    "currency": _selected("USD"),
    "bank_name": _selected("Marmara Bankası A.Ş."),
    "account_number": _selected("TR12 0006 2000 0000 0000 1234 56"),
    "statement_lines": [
        {
            "date": "2026-12-01",
            "amount": 2500.0,
            "description": "Tahsilat - Marmara Ticaret Ltd. Şti.",
            "reference": "EFT-001",
            "partner_name": "Marmara Ticaret Ltd. Şti.",
            "balance": 3500.0,
        },
        {
            "date": "2026-12-02",
            "amount": -1500.0,
            "description": "Kira ödemesi",
            "reference": "HAVALE-7788990011",
            "partner_name": None,
            "balance": 2000.0,
        },
        {
            "date": "2026-12-03",
            "amount": -250.0,
            "description": "Bilinmeyen masraf",
            "reference": None,
            "partner_name": "Tanınmayan Kişi",
            "balance": 1750.0,
        },
    ],
    "full_text_annotation": "MARMARA BANKASI HESAP EKSTRESİ",
    "extraction": {"bank_name": "Marmara Bankası A.Ş."},
}


@tagged("post_install", "-at_install")
class TestCompleteBankStatementOcr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_str("complete_ai_gateway.webhook_base_url", "http://odoo.local:8069")
        cls.journal = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.journal:
            cls.journal = cls.env["account.journal"].create(
                {
                    "name": "Bank OCR Test",
                    "type": "bank",
                    "code": "BNKOCR",
                    "company_id": cls.env.company.id,
                }
            )
        # Partner matched by name
        cls.partner_name = cls.env["res.partner"].create(
            {"name": "Marmara Ticaret Ltd. Şti."}
        )
        # Partner matched by VKN in the reference/description text
        cls.partner_vkn = cls.env["res.partner"].create(
            {"name": "Kira Malik Sahibi", "vat": "7788990011"}
        )

    def _create_draft_statement(self, attachment_name: str = "ekstre.pdf"):
        statement = (
            self.env["account.bank.statement"]
            .with_context(from_statement_view=True, skip_check_amounts_currencies=True)
            .create(
                {
                    "journal_id": self.journal.id,
                    "is_statement_posted": False,
                }
            )
        )
        self.env["ir.attachment"].create(
            {
                "name": attachment_name,
                "res_model": "account.bank.statement",
                "res_id": statement.id,
                "mimetype": "application/pdf",
                "raw": BinaryBytes(b"%PDF-1.4\nBank statement", filename=attachment_name),
            }
        )
        return statement

    def _apply_ocr(self, statement, result: dict, token: str = "bank-tok-001"):
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_parse_envelope(token)),
        ) as mock_parse:
            statement.action_ocr_digitize()
        self.assertIn("/api/extract/bank_statement/2/parse", mock_parse.call_args.args[0])
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(_get_result_envelope(result)),
                _mock_response({"jsonrpc": "2.0", "id": "3", "result": {"status": "success"}}),
            ],
        ):
            code, body = self.env["complete.ocr.job"].handle_webhook_token(token)
        return code, body

    def test_01_doc_type_accepted_by_gateway_and_job(self):
        gw = self.env["complete.ai.gateway"]
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_parse_envelope("tok-doc-type")),
        ) as mock_post:
            result = gw.ocr_parse("bank_statement", ["JVBERi0xLjQK"])
        self.assertEqual(result["document_token"], "tok-doc-type")
        self.assertIn("/api/extract/bank_statement/2/parse", mock_post.call_args.args[0])
        job = self.env["complete.ocr.job"].create(
            {
                "name": "ekstre.pdf",
                "doc_type": "bank_statement",
                "res_model": "account.bank.statement",
                "res_id": 0,
                "document_token": "tok-doc-type",
                "state": "processing",
            }
        )
        self.assertEqual(job.doc_type, "bank_statement")
        self.assertEqual(job._fields["doc_type"].selection[-1][0], "bank_statement")
        # Existing OCR doc types remain supported and unknown types are refused
        for supported in ("invoice", "expense", "applicant", "bank_statement"):
            with patch(
                "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
                return_value=_mock_response(_parse_envelope("t")),
            ):
                gw.ocr_parse(supported, ["JVBERi0xLjQK"])
        with self.assertRaises(UserError):
            gw.ocr_parse("unknown_type", ["JVBERi0xLjQK"])

    def test_02_parse_result_creates_statement_and_matched_lines(self):
        statement = self._create_draft_statement()
        self.assertFalse(statement.is_statement_posted)
        code, body = self._apply_ocr(statement, BANK_OCR_RESULT)
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "done")
        self.assertEqual(statement.ocr_state, "done")
        # Statement header from OCR
        self.assertEqual(str(statement.date), "2026-12-01")
        self.assertAlmostEqual(statement.balance_start, 1000.0, places=2)
        self.assertAlmostEqual(statement.balance_end_real, 1750.0, places=2)
        self.assertAlmostEqual(statement.balance_end, 1750.0, places=2)
        self.assertTrue(statement.is_complete)
        self.assertIn("Marmara Bankası A.Ş.", statement.reference or "")
        # Signed lines and dates
        self.assertEqual(len(statement.line_ids), 3)
        lines = statement.line_ids.sorted("sequence")
        self.assertEqual(
            [str(line.date) for line in lines], ["2026-12-01", "2026-12-02", "2026-12-03"]
        )
        self.assertEqual([round(line.amount, 2) for line in lines], [2500.0, -1500.0, -250.0])
        # Name match, VKN-in-text match, and unmatched partner left visible
        self.assertEqual(lines[0].partner_id, self.partner_name)
        self.assertEqual(lines[0].ocr_match_state, "matched")
        self.assertEqual(lines[1].partner_id, self.partner_vkn)
        self.assertEqual(lines[1].ocr_match_state, "matched")
        self.assertFalse(lines[2].partner_id)
        self.assertEqual(lines[2].ocr_match_state, "unmatched")
        self.assertEqual(lines[2].partner_name, "Tanınmayan Kişi")
        # Payment label/reference and idempotency key are stored on each line
        self.assertEqual(lines[0].payment_ref, "Tahsilat - Marmara Ticaret Ltd. Şti.")
        self.assertEqual(lines[0].ref, "EFT-001")
        self.assertTrue(all(line.ocr_line_key for line in lines))
        # Unmatched filter is reachable through the search filter domain
        unmatched = self.env["account.bank.statement.line"].search(
            [("statement_id", "=", statement.id), ("ocr_match_state", "=", "unmatched")]
        )
        self.assertEqual(unmatched, lines[2])

    def test_03_balance_mismatch_audit_note_and_incomplete(self):
        statement = self._create_draft_statement()
        mismatch = dict(BANK_OCR_RESULT)
        mismatch["balance_end"] = _selected(1800.0)
        code, _body = self._apply_ocr(statement, mismatch)
        self.assertEqual(code, 200)
        self.assertAlmostEqual(statement.balance_end_real, 1800.0, places=2)
        self.assertAlmostEqual(statement.balance_end, 1750.0, places=2)
        self.assertFalse(statement.is_complete)
        bodies = "\n".join(str(message.body or "") for message in statement.message_ids)
        self.assertIn("differs from computed ending balance", bodies)
        self.assertIn("1800.00", bodies)
        self.assertIn("1750.00", bodies)

    def test_04_currency_mismatch_and_unreadable_ocr_errors(self):
        statement = self._create_draft_statement()
        eur = self.env["res.currency"].with_context(active_test=False).search(
            [("name", "=", "EUR")], limit=1
        )
        if not eur:
            eur = self.env["res.currency"].create({"name": "EUR", "symbol": "€"})
        eur.active = True
        # Journal is USD -> OCR EUR must fail visibly without creating lines
        bad_currency = dict(BANK_OCR_RESULT)
        bad_currency["currency"] = _selected("EUR")
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_parse_envelope("bank-tok-err")),
        ):
            statement.action_ocr_digitize()
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(_get_result_envelope(bad_currency)),
                _mock_response({"jsonrpc": "2.0", "id": "3", "result": {"status": "success"}}),
            ],
        ):
            self.env["complete.ocr.job"].handle_webhook_token("bank-tok-err")
        self.assertEqual(statement.ocr_state, "error")
        self.assertIn("does not match", statement.ocr_error or "")
        self.assertFalse(statement.line_ids)
        # Empty / unreadable OCR result also errors clearly
        statement2 = self._create_draft_statement("bos.pdf")
        with self.assertRaises(UserError):
            statement2._ocr_apply_result({})
        with self.assertRaises(UserError):
            statement2._ocr_apply_result(
                {
                    "statement_lines": [{"description": "okunamaz", "amount": "??"}],
                    "extraction": {},
                }
            )
        self.assertFalse(statement2.line_ids)

    def test_05_idempotent_redigitize_replaces_only_ocr_lines(self):
        statement = self._create_draft_statement()
        self._apply_ocr(statement, BANK_OCR_RESULT, token="tok-idem")
        self.assertEqual(len(statement.line_ids), 3)
        # A manual line is kept when OCR is applied again
        self.env["account.bank.statement.line"].with_context(from_statement_view=True).create(
            {
                "statement_id": statement.id,
                "journal_id": self.journal.id,
                "date": "2026-11-30",
                "payment_ref": "Manuel satır",
                "amount": 100.0,
            }
        )
        self._apply_ocr(statement, BANK_OCR_RESULT, token="tok-idem-2")
        ocr_lines = statement.line_ids.filtered("ocr_line_key")
        manual_lines = statement.line_ids - ocr_lines
        self.assertEqual(len(ocr_lines), 3)
        self.assertEqual(len(manual_lines), 1)
        self.assertEqual(manual_lines.payment_ref, "Manuel satır")

    def test_06_upload_wizard_creates_draft_statements_and_dispatches(self):
        att1 = self.env["ir.attachment"].create(
            {
                "name": "ekstre1.pdf",
                "mimetype": "application/pdf",
                "raw": BinaryBytes(b"%PDF-1.4\nStatement 1", filename="ekstre1.pdf"),
            }
        )
        att2 = self.env["ir.attachment"].create(
            {
                "name": "ekstre2.png",
                "mimetype": "image/png",
                "raw": BinaryBytes(b"\x89PNG\r\n\x1a\nStatement 2", filename="ekstre2.png"),
            }
        )
        wizard = self.env["complete.bank.statement.ocr.upload.wizard"].create(
            {
                "journal_id": self.journal.id,
                "attachment_ids": [(6, 0, [att1.id, att2.id])],
                "auto_digitize": True,
            }
        )
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(_parse_envelope("wiz-1")),
                _mock_response(_parse_envelope("wiz-2")),
            ],
        ):
            action = wizard.action_upload_and_digitize()
        self.assertEqual(action["res_model"], "account.bank.statement")
        self.assertEqual(action["view_mode"], "list,form")
        created_ids = action["domain"][0][2]
        self.assertEqual(len(created_ids), 2)
        statements = self.env["account.bank.statement"].browse(created_ids)
        self.assertTrue(all(not s.is_statement_posted for s in statements))
        self.assertTrue(all(s.ocr_state == "processing" for s in statements))
        self.assertTrue(all(s.journal_id == self.journal for s in statements))
        self.assertTrue(all(s.attachment_ids for s in statements))

    def test_07_posted_statement_cannot_be_redigitized(self):
        statement = self._create_draft_statement()
        statement.is_statement_posted = True
        with self.assertRaises(UserError):
            statement.action_ocr_digitize()
