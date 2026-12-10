# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
from datetime import datetime
from unittest.mock import MagicMock, patch

from odoo.addons.l10n_tr_nilvera.lib.nilvera_client import NilveraClient
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


def _mock_http_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    if isinstance(json_data, Exception):
        resp.json.side_effect = json_data
    else:
        resp.json.return_value = json_data if json_data is not None else {}
    return resp


@tagged("post_install", "-at_install", "post_install_l10n")
class TestTrNilveraEdispatchQuality(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tr = cls.env.ref("base.tr")
        us = cls.env.ref("base.us")
        cls.tr_company = cls.env["res.company"].create(
            {
                "name": "TR Test Lojistik",
                "country_id": tr.id,
                "l10n_tr_nilvera_api_key": "demo-tr-key-023b",
                "l10n_tr_nilvera_use_test_env": True,
            }
        )
        cls.tr_company_nokey = cls.env["res.company"].create(
            {"name": "TR No Key Co", "country_id": tr.id}
        )
        cls.us_company = cls.env["res.company"].create(
            {"name": "US Test Warehouse", "country_id": us.id}
        )
        cls.tr_wh = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.tr_company.id)], limit=1
        )
        cls.tr_wh_nokey = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.tr_company_nokey.id)], limit=1
        )
        cls.us_wh = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.us_company.id)], limit=1
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "Anadolu Tedarik Test", "country_id": tr.id}
        )
        cls.product_a = cls.env["product.product"].create(
            {"name": "Valve DN50", "default_code": "VLV-050", "is_storable": True}
        )
        cls.product_b = cls.env["product.product"].create(
            {"name": "Gauge 10 Bar", "default_code": "PRG-010", "is_storable": True}
        )
        cls.unit_count_type = cls.env.ref("l10n_tr_nilvera_edispatch_quality.test_type_unit_count")
        cls.team = cls.env["quality.alert.team"].create(
            {"name": "TR Quality Team", "company_id": cls.tr_company.id}
        )
        cls.qcp_seq = cls.env["ir.sequence"].sudo().search(
            [("code", "=", "quality.point")], order="id asc", limit=1
        )

    def _make_receipt(self, company=None, wh=None, qty=10.0, with_xml=True, doc_uuid="uuid-tr-1"):
        comp = company or self.tr_company
        warehouse = wh or self.tr_wh
        supplier_loc = self.env.ref("stock.stock_location_suppliers")
        pick = (
            self.env["stock.picking"]
            .with_company(comp)
            .create(
                {
                    "company_id": comp.id,
                    "location_dest_id": warehouse.lot_stock_id.id,
                    "location_id": supplier_loc.id,
                    "l10n_tr_nilvera_uuid": doc_uuid,
                    "partner_id": self.vendor.id,
                    "picking_type_id": warehouse.in_type_id.id,
                    "scheduled_date": datetime(2026, 6, 15, 22, 30, 0),
                }
            )
        )
        move = (
            self.env["stock.move"]
            .with_company(comp)
            .create(
                {
                    "company_id": comp.id,
                    "date": datetime(2026, 6, 15, 22, 30, 0),
                    "description_picking": "Brass valve body",
                    "location_dest_id": warehouse.lot_stock_id.id,
                    "location_id": supplier_loc.id,
                    "picking_id": pick.id,
                    "product_id": self.product_a.id,
                    "uom_id": self.product_a.uom_id.id,
                    "product_uom_qty": qty,
                }
            )
        )
        if with_xml:
            xml_att = self.env["ir.attachment"].create(
                {
                    "mimetype": "application/xml",
                    "name": "inbound.xml",
                    "raw": b"<DespatchAdvice/>",
                    "res_field": "l10n_tr_nilvera_edispatch_xml_file",
                    "res_id": pick.id,
                    "res_model": "stock.picking",
                }
            )
            pick.l10n_tr_nilvera_edispatch_xml_id = xml_att.id
        return pick, move

    def _make_unit_check(self, pick, ref_name="QCHK/00042"):
        return (
            self.env["quality.check"]
            .with_company(pick.company_id)
            .create(
                {
                    "company_id": pick.company_id.id,
                    "measure_on": "operation",
                    "name": ref_name,
                    "picking_id": pick.id,
                    "team_id": self.team.id,
                    "test_type_id": self.unit_count_type.id,
                    "title": "Inbound Unit Count",
                }
            )
        )

    def test_a01_metadata_and_seed_records(self):
        mod = self.env["ir.module.module"].sudo()._get("l10n_tr_nilvera_edispatch_quality")
        self.assertEqual(mod.state, "installed")
        self.assertTrue(mod.auto_install)
        self.assertEqual(self.unit_count_type.technical_name, "unit_count")
        cron_in = self.env.ref(
            "l10n_tr_nilvera_edispatch_quality.cron_tr_edispatch_purchase_response_status"
        )
        cron_out = self.env.ref(
            "l10n_tr_nilvera_edispatch_quality.cron_tr_edispatch_sale_response_status"
        )
        self.assertEqual((cron_in.interval_number, cron_in.interval_type), (12, "hours"))
        self.assertEqual((cron_out.interval_number, cron_out.interval_type), (12, "hours"))

    def test_a02_quality_point_eligibility_and_onchange(self):
        pt_model = self.env["quality.point"]
        draft = pt_model.new(
            {
                "company_id": self.tr_company.id,
                "measure_on": "product",
                "picking_type_ids": [(6, 0, [self.tr_wh.in_type_id.id])],
                "team_id": self.team.id,
                "test_type_id": self.unit_count_type.id,
            }
        )
        draft._compute_l10n_tr_show_unit_count()
        self.assertTrue(draft.l10n_tr_show_unit_count)
        draft._onchange_l10n_tr_unit_count_measure_on()
        self.assertEqual(draft.measure_on, "operation")

        valid_pt = pt_model.create(
            {
                "company_id": self.tr_company.id,
                "measure_on": "operation",
                "picking_type_ids": [(6, 0, [self.tr_wh.in_type_id.id])],
                "team_id": self.team.id,
                "test_type_id": self.unit_count_type.id,
                "title": "TR Receipt Check",
            }
        )
        self.assertTrue(valid_pt.exists())

        with self.assertRaises(ValidationError):
            pt_model.create(
                {
                    "company_id": self.us_company.id,
                    "measure_on": "operation",
                    "picking_type_ids": [(6, 0, [self.us_wh.in_type_id.id])],
                    "team_id": self.team.id,
                    "test_type_id": self.unit_count_type.id,
                }
            )
        with self.assertRaises(ValidationError):
            pt_model.create(
                {
                    "company_id": self.tr_company.id,
                    "measure_on": "product",
                    "picking_type_ids": [(6, 0, [self.tr_wh.in_type_id.id])],
                    "team_id": self.team.id,
                    "test_type_id": self.unit_count_type.id,
                }
            )
        with self.assertRaises(ValidationError):
            pt_model.create(
                {
                    "company_id": self.tr_company.id,
                    "measure_on": "operation",
                    "picking_type_ids": [(6, 0, [self.tr_wh.out_type_id.id])],
                    "team_id": self.team.id,
                    "test_type_id": self.unit_count_type.id,
                }
            )

    def test_a03_counted_formulas_and_constraints(self):
        pick, _mv = self._make_receipt(qty=10.0)
        chk = self._make_unit_check(pick)
        self.assertTrue(chk._is_pass_fail_applicable())
        line = chk.l10n_tr_response_line_ids
        self.assertEqual(len(line), 1)
        line.write({"received_qty": 12.0, "rejected_qty": 4.0, "rejection_reason": "Dented valve"})
        self.assertEqual(line.accepted_qty, 6.0)
        self.assertEqual(line.missing_qty, 0.0)
        self.assertEqual(line.excess_qty, 2.0)

        with self.assertRaises(ValidationError):
            line.write({"received_qty": 5.0, "rejected_qty": 4.0, "excess_qty": 2.0})
        with self.assertRaises(ValidationError):
            line.write(
                {
                    "received_qty": 10.0,
                    "rejected_qty": 2.0,
                    "excess_qty": 0.0,
                    "rejection_reason": "  ",
                }
            )

    def test_a04_a05_serial_and_payload_generation(self):
        self.qcp_seq.prefix = "abc"
        pick, _mv = self._make_receipt(qty=10.0, doc_uuid="uuid-payload-1")
        chk = self._make_unit_check(pick, ref_name="QCHK/00042")
        line = chk.l10n_tr_response_line_ids
        line.write({"received_qty": 12.0, "rejected_qty": 4.0, "rejection_reason": "Cracked seal"})

        payload = pick._l10n_tr_get_dispatch_response_values()
        # 2026-06-15 22:30:00 UTC -> 2026-06-16 01:30:00 Europe/Istanbul (UTC+3)
        self.assertEqual(payload["Serie"], "ABC2026000000042")
        self.assertEqual(payload["DeliveryDateTime"], "2026-06-16T01:30:00")
        self.assertEqual(payload["DespatchUUID"], "uuid-payload-1")
        self.assertEqual(payload["Notes"], ["Cracked seal"])
        self.assertNotIn("AcceptAll", payload)
        ans = payload["DespatchAnswerLines"][0]
        self.assertEqual(ans["Index"], 0)
        self.assertEqual(ans["Received"]["Value"], 12.0)
        self.assertEqual(ans["Rejected"]["Value"], 4.0)
        self.assertEqual(ans["Oversupply"]["Value"], 2.0)
        self.assertEqual(ans["Short"]["Value"], 0.0)
        self.assertEqual(ans["RejectReason"], "Cracked seal")
        self.assertEqual(ans["SellerCode"], "VLV-050")
        self.assertNotIn("QuantityPrice", ans)
        self.assertNotIn("LineTotal", ans)

        # Linked purchase price including explicit 0.0
        with patch.object(type(line), "_l10n_tr_get_unit_price", return_value=0.0):
            zero_price_ans = chk._l10n_tr_get_response_payload()[0]
            self.assertEqual(zero_price_ans["QuantityPrice"], 0.0)
            self.assertEqual(zero_price_ans["LineTotal"], 0.0)

        # Full acceptance omits DespatchAnswerLines
        line.write({"received_qty": 10.0, "rejected_qty": 0.0, "rejection_reason": False})
        full_payload = pick._l10n_tr_get_dispatch_response_values()
        self.assertTrue(full_payload["AcceptAll"])
        self.assertNotIn("DespatchAnswerLines", full_payload)

        # A5: invalid sequence prefixes rejected
        for bad_prefix in ("", "AB", "ABCD", "A1B"):
            self.qcp_seq.prefix = bad_prefix
            pick_bad, _ = self._make_receipt(qty=5.0, doc_uuid=f"uuid-bad-{bad_prefix}")
            self._make_unit_check(pick_bad, ref_name="QCHK/1")
            with self.assertRaises(UserError):
                pick_bad._l10n_tr_get_response_serial_number()

    def test_a06_wizard_sync_and_post_inspection_freeze(self):
        pick, mv = self._make_receipt(qty=10.0)
        chk = self._make_unit_check(pick)
        wiz = self.env["quality.check.wizard"].create(
            {"check_ids": [(6, 0, [chk.id])], "current_check_id": chk.id}
        )
        self.assertEqual(wiz.quality_state, "none")
        self.assertEqual(len(wiz.l10n_tr_count_line_ids), 1)
        wiz.l10n_tr_count_line_ids.write({"received_qty": 8.0})
        wiz.do_pass()
        self.assertEqual(chk.quality_state, "pass")
        self.assertEqual(chk.l10n_tr_response_line_ids.received_qty, 8.0)
        self.assertEqual(mv.quantity, 8.0)

        mv.product_uom_qty = 25.0
        self.env["stock.move"].with_company(self.tr_company).create(
            {
                "company_id": self.tr_company.id,
                "location_dest_id": self.tr_wh.lot_stock_id.id,
                "location_id": self.env.ref("stock.stock_location_suppliers").id,
                "picking_id": pick.id,
                "product_id": self.product_b.id,
                "uom_id": self.product_b.uom_id.id,
                "product_uom_qty": 3.0,
            }
        )
        self.assertEqual(len(chk.l10n_tr_response_line_ids), 1)
        self.assertEqual(chk.l10n_tr_response_line_ids.product_uom_qty, 10.0)

    def test_a07_a08_readiness_submission_3009_409_and_errors(self):
        self.qcp_seq.prefix = "QCP"
        pick, _mv = self._make_receipt(qty=10.0, doc_uuid="uuid-send-1")
        chk = self._make_unit_check(pick, ref_name="QC00007")
        self.assertFalse(pick.l10n_tr_nilvera_response_ready)
        with self.assertRaises(UserError):
            pick.action_l10n_tr_send_dispatch_response()

        chk.l10n_tr_response_line_ids.write({"received_qty": 10.0})
        chk.do_pass()
        self.assertTrue(pick.l10n_tr_nilvera_response_ready)

        calls = []

        def fake_send_ok(_client, method, endpoint, **kwargs):
            calls.append((method, endpoint))
            return _mock_http_response(200, {"UUID": "ok"})

        with patch.object(NilveraClient, "request", autospec=True, side_effect=fake_send_ok):
            pick.action_l10n_tr_send_dispatch_response()
        self.assertEqual(calls, [("POST", "/edespatch/Purchase/SendAnswer")])
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "sent")
        self.assertTrue(pick.l10n_tr_nilvera_response_json_id)
        self.assertIn(
            pick.l10n_tr_nilvera_response_json_id,
            pick._get_mail_thread_data_attachments(),
        )
        self.assertFalse(pick.l10n_tr_nilvera_response_ready)

        # A8: 3009 registers series and retries once
        pick_3009, _ = self._make_receipt(qty=5.0, doc_uuid="uuid-3009")
        chk_3009 = self._make_unit_check(pick_3009, ref_name="QC00008")
        chk_3009.l10n_tr_response_line_ids.write({"received_qty": 5.0})
        chk_3009.do_pass()
        seq_calls = []

        def fake_3009(_client, method, endpoint, **kwargs):
            seq_calls.append((method, endpoint, kwargs.get("json")))
            if len(seq_calls) == 1:
                return _mock_http_response(
                    400, {"Errors": [{"Code": 3009, "Description": "Missing series"}]}
                )
            if endpoint == "/edespatch/AnswerSeries":
                return {}
            return _mock_http_response(200, {})

        with patch.object(NilveraClient, "request", autospec=True, side_effect=fake_3009):
            pick_3009.action_l10n_tr_send_dispatch_response()
        self.assertEqual(
            [c[1] for c in seq_calls],
            [
                "/edespatch/Purchase/SendAnswer",
                "/edespatch/AnswerSeries",
                "/edespatch/Purchase/SendAnswer",
            ],
        )
        self.assertEqual(
            seq_calls[1][2], {"IsActive": True, "IsDefault": False, "Name": "QCP"}
        )
        self.assertEqual(pick_3009.l10n_tr_nilvera_response_status, "sent")

        # A8: HTTP 409 marks sent without error
        pick_409, _ = self._make_receipt(qty=2.0, doc_uuid="uuid-409")
        chk_409 = self._make_unit_check(pick_409, ref_name="QC00009")
        chk_409.l10n_tr_response_line_ids.write({"received_qty": 2.0})
        chk_409.do_pass()
        with patch.object(
            NilveraClient, "request", return_value=_mock_http_response(409, {})
        ):
            pick_409.action_l10n_tr_send_dispatch_response()
        self.assertEqual(pick_409.l10n_tr_nilvera_response_status, "sent")

        # A8: HTTP 401 and 500 raise UserError
        for err_code in (401, 403, 500):
            pick_err, _ = self._make_receipt(qty=1.0, doc_uuid=f"uuid-{err_code}")
            chk_err = self._make_unit_check(pick_err, ref_name=f"QC00{err_code}")
            chk_err.l10n_tr_response_line_ids.write({"received_qty": 1.0})
            chk_err.do_pass()
            with (
                patch.object(
                    NilveraClient, "request", return_value=_mock_http_response(err_code, {})
                ),
                self.assertRaises(UserError),
            ):
                pick_err.action_l10n_tr_send_dispatch_response()

    def test_a09_a10_status_sync_documents_and_crons(self):
        pick_in, _ = self._make_receipt(qty=4.0, doc_uuid="uuid-poll-in")
        pick_in.l10n_tr_nilvera_response_status = "sent"
        pick_nokey, _ = self._make_receipt(
            company=self.tr_company_nokey, wh=self.tr_wh_nokey, qty=2.0, doc_uuid="uuid-nokey"
        )
        pick_nokey.l10n_tr_nilvera_response_status = "sent"
        pick_us, _ = self._make_receipt(
            company=self.us_company, wh=self.us_wh, qty=2.0, doc_uuid="uuid-us"
        )
        pick_us.l10n_tr_nilvera_response_status = "sent"
        pick_out = self.env["stock.picking"].with_company(self.tr_company).create(
            {
                "company_id": self.tr_company.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "location_id": self.tr_wh.lot_stock_id.id,
                "l10n_tr_nilvera_send_status": "succeed",
                "l10n_tr_nilvera_uuid": "uuid-poll-out",
                "partner_id": self.vendor.id,
                "picking_type_id": self.tr_wh.out_type_id.id,
            }
        )

        # No Answer object -> waiting
        with patch.object(NilveraClient, "request", return_value={}):
            pick_in.action_l10n_tr_nilvera_get_response_status()
        self.assertEqual(pick_in.l10n_tr_nilvera_response_status, "waiting")

        # Unrecognized AnswerCode in cron -> single error message across 2 runs
        msg_before = len(pick_in.message_ids)
        with patch.object(
            NilveraClient, "request", return_value={"Answer": {"AnswerCode": "bogusCode"}}
        ):
            self.env["stock.picking"]._cron_tr_sync_purchase_response_status()
            self.env["stock.picking"]._cron_tr_sync_purchase_response_status()
        self.assertEqual(pick_in.l10n_tr_nilvera_response_status, "error")
        self.assertEqual(len(pick_in.message_ids), msg_before + 1)
        self.assertEqual(pick_nokey.l10n_tr_nilvera_response_status, "sent")
        self.assertEqual(pick_us.l10n_tr_nilvera_response_status, "sent")

        # Settled response downloads XML + PDF for incoming and PDF only for outgoing
        pdf_b64 = base64.b64encode(b"%PDF-1.4 sample").decode("ascii")
        visited = []

        def fake_settled(_client, _method, endpoint, **_kwargs):
            visited.append(endpoint)
            if endpoint.endswith("/Status"):
                code = "acceptAll" if "Purchase" in endpoint else "documentAnsweredAutomatically"
                return {"Answer": {"AnswerCode": code}}
            if endpoint.endswith("/xml"):
                return "<ReceiptAdvice/>"
            return pdf_b64

        with patch.object(NilveraClient, "request", autospec=True, side_effect=fake_settled):
            self.env["stock.picking"]._cron_tr_sync_purchase_response_status()
            self.env["stock.picking"]._cron_tr_sync_sale_response_status()
        self.assertEqual(pick_in.l10n_tr_nilvera_response_status, "accepted")
        self.assertTrue(pick_in.l10n_tr_nilvera_response_xml_id)
        self.assertTrue(pick_in.l10n_tr_nilvera_response_pdf_id)
        self.assertEqual(pick_out.l10n_tr_nilvera_response_status, "accepted_automatically")
        self.assertFalse(pick_out.l10n_tr_nilvera_response_xml_id)
        self.assertTrue(pick_out.l10n_tr_nilvera_response_pdf_id)
        self.assertFalse(any("uuid-nokey" in ep or "uuid-us" in ep for ep in visited))

    def test_a11_response_and_count_line_acls(self):
        base_user = self.env["res.users"].create(
            {
                "company_id": self.tr_company.id,
                "company_ids": [(6, 0, [self.tr_company.id])],
                "email": "plain.tr@example.test",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
                "login": "plain_tr_023b",
                "name": "Plain User TR",
            }
        )
        qa_user = self.env["res.users"].create(
            {
                "company_id": self.tr_company.id,
                "company_ids": [(6, 0, [self.tr_company.id])],
                "email": "qa.tr@example.test",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("quality.group_quality_user").id,
                        ],
                    )
                ],
                "login": "qa_tr_023b",
                "name": "QA User TR",
            }
        )
        pick, _mv = self._make_receipt(qty=6.0)
        chk = self._make_unit_check(pick)
        line = chk.l10n_tr_response_line_ids
        self.assertEqual(line.with_user(base_user).product_uom_qty, 6.0)
        with self.assertRaises(AccessError):
            line.with_user(base_user).write({"received_qty": 3.0})
        line.with_user(qa_user).write({"received_qty": 6.0})
        self.assertEqual(line.received_qty, 6.0)
        self.env["l10n_tr.edispatch.count.line"].with_user(qa_user).check_access("create")
        with self.assertRaises(AccessError):
            self.env["l10n_tr.edispatch.count.line"].with_user(base_user).check_access("read")
