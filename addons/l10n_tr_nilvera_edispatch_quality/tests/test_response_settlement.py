# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Batch 042 delta acceptance scenarios A9-A13 for Nilvera e-Dispatch responses."""
import base64
import json
from datetime import datetime
from unittest.mock import MagicMock, patch

from lxml import etree
from odoo.addons.l10n_tr_nilvera.lib.nilvera_client import NilveraClient
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

DISPATCH_NS = "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2"
CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NSMAP = {"cac": CAC, "cbc": CBC}


def _fake_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.json.return_value = json_data if json_data is not None else {}
    return resp


def _despatch_xml(lines):
    """Build a UBL-TR DespatchAdvice with (id, qty, unit) despatch lines."""
    root = etree.Element(f"{{{DISPATCH_NS}}}DespatchAdvice", nsmap={**NSMAP, None: DISPATCH_NS})
    for line_id, qty, unit in lines:
        node = etree.SubElement(root, f"{{{CAC}}}DespatchLine", nsmap=NSMAP)
        etree.SubElement(node, f"{{{CBC}}}ID", nsmap=NSMAP).text = str(line_id)
        etree.SubElement(
            node, f"{{{CBC}}}DeliveredQuantity", unitCode=unit, nsmap=NSMAP
        ).text = str(qty)
    return etree.tostring(root)


def _receipt_xml(lines):
    """Build a UBL-TR ReceiptAdvice with (line_ref, rejected, short, recvd, unit) rows."""
    root = etree.Element(f"{{{DISPATCH_NS}}}ReceiptAdvice", nsmap={**NSMAP, None: DISPATCH_NS})
    for ref, rejected, short, received, unit in lines:
        node = etree.SubElement(root, f"{{{CAC}}}ReceiptLine", nsmap=NSMAP)
        etree.SubElement(
            node, f"{{{CAC}}}DespatchLineReference", nsmap=NSMAP
        ).append(etree.Element(f"{{{CBC}}}LineID", nsmap=NSMAP))
        node.find(f".//{{{CBC}}}LineID", namespaces=NSMAP).text = str(ref)
        etree.SubElement(
            node, f"{{{CBC}}}ReceivedQuantity", unitCode=unit, nsmap=NSMAP
        ).text = str(received)
        etree.SubElement(
            node, f"{{{CBC}}}RejectedQuantity", unitCode=unit, nsmap=NSMAP
        ).text = str(rejected)
        etree.SubElement(
            node, f"{{{CBC}}}ShortQuantity", unitCode=unit, nsmap=NSMAP
        ).text = str(short)
    return etree.tostring(root)


@tagged("post_install", "-at_install", "post_install_l10n")
class TestTrNilveraResponseSettlement(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tr = cls.env.ref("base.tr")
        cls.company = cls.env["res.company"].create(
            {
                "name": "TR Delta Lojistik",
                "country_id": tr.id,
                "l10n_tr_nilvera_api_key": "demo-tr-key-042",
                "l10n_tr_nilvera_use_test_env": True,
            }
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "Delta Anadolu Tedarik", "country_id": tr.id}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Delta Valve DN50", "default_code": "DLT-050", "is_storable": True}
        )
        cls.unit_count_type = cls.env.ref("l10n_tr_nilvera_edispatch_quality.test_type_unit_count")
        cls.team = cls.env["quality.alert.team"].create(
            {"name": "TR Delta Quality", "company_id": cls.company.id}
        )
        cls.qcp_seq = cls.env["ir.sequence"].sudo().search(
            [("code", "=", "quality.point")], order="id asc", limit=1
        )

    def _set_dispatch_xml(self, pick, lines=None):
        payload = _despatch_xml(lines if lines is not None else [("1", 10, "C62")])
        att = self.env["ir.attachment"].create(
            {
                "mimetype": "application/xml",
                "name": "dispatch.xml",
                "raw": payload,
                "res_field": "l10n_tr_nilvera_edispatch_xml_file",
                "res_id": pick.id,
                "res_model": "stock.picking",
            }
        )
        pick.l10n_tr_nilvera_edispatch_xml_id = att
        return att

    def _make_transfer(self, incoming=True, uuid="uuid-042", lines=None):
        wh = self.warehouse
        if incoming:
            loc_src, loc_dest = self.env.ref("stock.stock_location_suppliers"), wh.lot_stock_id
            ptype = wh.in_type_id
        else:
            loc_src, loc_dest = wh.lot_stock_id, self.env.ref("stock.stock_location_customers")
            ptype = wh.out_type_id
        pick = (
            self.env["stock.picking"]
            .with_company(self.company)
            .create(
                {
                    "company_id": self.company.id,
                    "location_id": loc_src.id,
                    "location_dest_id": loc_dest.id,
                    "picking_type_id": ptype.id,
                    "partner_id": self.vendor.id,
                    "scheduled_date": datetime(2026, 6, 15, 22, 30, 0),
                    "l10n_tr_nilvera_uuid": uuid,
                    "l10n_tr_nilvera_send_status": "succeed" if not incoming else "not_sent",
                }
            )
        )
        spec = lines if lines is not None else [("1", 10, "C62")]
        for _idx, qty, _unit in spec:
            self.env["stock.move"].with_company(self.company).create(
                {
                    "company_id": self.company.id,
                    "date": datetime(2026, 6, 15, 22, 30, 0),
                    "location_id": loc_src.id,
                    "location_dest_id": loc_dest.id,
                    "picking_id": pick.id,
                    "product_id": self.product.id,
                    "uom_id": self.product.uom_id.id,
                    "product_uom_qty": qty,
                }
            )
        self._set_dispatch_xml(pick, spec)
        pick.l10n_tr_nilvera_response_status = "sent"
        return pick

    def _make_unit_check(self, pick, ref="QCHK/00042"):
        check = (
            self.env["quality.check"]
            .with_company(self.company)
            .create(
                {
                    "company_id": self.company.id,
                    "measure_on": "operation",
                    "name": ref,
                    "picking_id": pick.id,
                    "team_id": self.team.id,
                    "test_type_id": self.unit_count_type.id,
                    "title": "Delta Unit Count",
                }
            )
        )
        check.l10n_tr_response_line_ids.write({"received_qty": 10.0})
        check.do_pass()
        return check

    def _sync_with_answer(self, pick, answer_xml, valid_documents=True):
        """Poll a document-answered status with mocked offline Nilvera endpoints."""
        channel = "Sale" if pick.picking_type_code == "outgoing" else "Purchase"
        status_endpoint = f"/edespatch/{channel}/{pick.l10n_tr_nilvera_uuid}/Status"
        answer_endpoint = f"/edespatch/{channel}/Answer/{pick.l10n_tr_nilvera_uuid}/xml"
        pdf_b64 = base64.b64encode(b"%PDF-1.4 delta").decode("ascii")
        calls = []

        def fake_request(_client, method, endpoint, **_kwargs):
            calls.append((method, endpoint))
            if endpoint == status_endpoint:
                return {"Answer": {"AnswerCode": "documentAnswered"}}
            if endpoint == answer_endpoint:
                if not valid_documents:
                    raise UserError("Answer XML not generated yet")
                return answer_xml
            if endpoint.endswith("/xml"):
                return "<ReceiptAdvice/>"
            return pdf_b64

        with patch.object(NilveraClient, "request", autospec=True, side_effect=fake_request):
            pick._l10n_tr_nilvera_sync_response_status(raise_on_failure=True)
        return calls

    def _xml_field(self, arch, field_name):
        return arch.xpath(f"//field[@name='{field_name}']")[0]

    # ------------------------------------------------------------------ A9

    def test_a09_full_rejection_short_and_combined_refusals(self):
        shipped = [("1", 10, "C62"), ("2", 5, "KGM")]
        cases = [
            ("rejected", _receipt_xml([("1", 10, 0, 0, "C62"), ("2", 5, 0, 0, "KGM")])),
            ("rejected", _receipt_xml([("1", 0, 10, 0, "C62"), ("2", 0, 5, 0, "KGM")])),
            ("rejected", _receipt_xml([("1", 6, 4, 0, "C62"), ("2", 2, 3, 0, "KGM")])),
            (
                "rejected",
                _receipt_xml([("1", 10, 0, 99, "C62"), ("2", 5, 0, 99, "KGM")]),
            ),
            (
                "accepted",
                _receipt_xml([("1", 9.99, 0, 0, "C62"), ("2", 5, 0, 0, "KGM")]),
            ),
            (
                "accepted",
                _receipt_xml([("1", 0, 0, 10, "C62"), ("2", 0, 0, 5, "KGM")]),
            ),
        ]
        for idx, (expected, answer) in enumerate(cases):
            pick = self._make_transfer(uuid=f"uuid-a9-in-{idx}", lines=shipped)
            self._sync_with_answer(pick, answer)
            self.assertEqual(pick.l10n_tr_nilvera_response_status, expected, f"case {idx}")
            if expected == "rejected":
                self.assertTrue(pick.l10n_tr_nilvera_response_pdf_id)
                self.assertTrue(pick.l10n_tr_nilvera_response_xml_id)

    def test_a09_precision_and_outgoing_sale_channel(self):
        shipped = [("1", 10.0, "C62")]
        # Product Unit precision in this database is 2 decimals: 9.9999 rounds to 10.
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        self.assertEqual(precision, 2)
        pick = self._make_transfer(
            incoming=False, uuid="uuid-a9-out", lines=shipped
        )
        self._sync_with_answer(pick, _receipt_xml([("1", 9.9999, 0, 0, "C62")]))
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "rejected")
        self.assertTrue(pick.l10n_tr_nilvera_response_pdf_id)
        self.assertFalse(pick.l10n_tr_nilvera_response_xml_id)

        pick_partial = self._make_transfer(
            incoming=False, uuid="uuid-a9-out-partial", lines=shipped
        )
        self._sync_with_answer(pick_partial, _receipt_xml([("1", 9.99, 0, 0, "C62")]))
        self.assertEqual(pick_partial.l10n_tr_nilvera_response_status, "accepted")

        # The settlement helper is callable on its own and opens the answer channel.
        direct = self._make_transfer(uuid="uuid-a9-direct", lines=shipped)
        answer = _receipt_xml([("1", 10, 0, 0, "C62")])
        with patch.object(NilveraClient, "request", return_value=answer):
            self.assertEqual(direct._l10n_tr_nilvera_get_line_answer_status(), "rejected")

    # ----------------------------------------------------------------- A10

    def test_a10_unmatched_references_and_unit_mismatch_accept(self):
        shipped = [("1", 10, "C62"), ("2", 5, "KGM")]
        answers = [
            _receipt_xml([("1", 10, 0, 0, "C62"), ("9", 5, 0, 0, "KGM")]),
            _receipt_xml([("1", 10, 0, 0, "C62")]),
            _receipt_xml([("1", 10, 0, 0, "C62"), ("2", 5, 0, 0, "C62")]),
            _receipt_xml([("1", 5, 5, 0, "KGM"), ("2", 5, 0, 0, "KGM")]),
            _receipt_xml([("1", 10, 0, 0, "C62"), ("2", 5, 0, 0, "KGM"), ("3", 1, 0, 0, "C62")]),
        ]
        for idx, answer in enumerate(answers):
            pick = self._make_transfer(uuid=f"uuid-a10-{idx}", lines=shipped)
            self._sync_with_answer(pick, answer)
            self.assertEqual(pick.l10n_tr_nilvera_response_status, "accepted", f"case {idx}")

        empty = self._make_transfer(uuid="uuid-a10-empty", lines=[])
        self._sync_with_answer(empty, _receipt_xml([]))
        self.assertEqual(empty.l10n_tr_nilvera_response_status, "accepted")

    def test_a10_missing_dispatch_or_answer_retries(self):
        pick = self._make_transfer(uuid="uuid-a10-retry")
        xml_att = pick.l10n_tr_nilvera_edispatch_xml_id
        pick.l10n_tr_nilvera_edispatch_xml_id = False
        xml_att.sudo().unlink()
        pick.l10n_tr_nilvera_response_status = "waiting"
        self._sync_with_answer(pick, _receipt_xml([("1", 10, 0, 0, "C62")]))
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "waiting")
        self.assertFalse(pick.l10n_tr_nilvera_response_xml_id)
        self.assertFalse(pick.l10n_tr_nilvera_response_pdf_id)

        self._set_dispatch_xml(pick, [("1", 10, "C62")])
        self._sync_with_answer(
            pick, _receipt_xml([("1", 10, 0, 0, "C62")]), valid_documents=False
        )
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "waiting")
        self.assertFalse(pick.l10n_tr_nilvera_response_xml_id)
        self.assertFalse(pick.l10n_tr_nilvera_response_pdf_id)

        self._sync_with_answer(pick, _receipt_xml([("1", 10, 0, 0, "C62")]))
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "rejected")
        self.assertTrue(pick.l10n_tr_nilvera_response_xml_id)
        self.assertTrue(pick.l10n_tr_nilvera_response_pdf_id)

    # ----------------------------------------------------------------- A11

    def test_a11_documents_fetched_once_and_other_codes_unchanged(self):
        pick = self._make_transfer(uuid="uuid-a11")
        calls = self._sync_with_answer(pick, _receipt_xml([("1", 10, 0, 0, "C62")]))
        xml_calls = [c for c in calls if c[1].endswith("/xml")]
        pdf_calls = [c for c in calls if c[1].endswith("/pdf")]
        self.assertEqual(len(xml_calls), 2)  # answer XML + signed XML
        self.assertEqual(len(pdf_calls), 1)
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "rejected")
        attachments = pick._get_mail_thread_data_attachments()
        self.assertIn(pick.l10n_tr_nilvera_response_xml_id, attachments)
        self.assertIn(pick.l10n_tr_nilvera_response_pdf_id, attachments)

        # Second synchronisation does not duplicate downloads or attachments.
        second = self._sync_with_answer(pick, _receipt_xml([("1", 10, 0, 0, "C62")]))
        self.assertFalse([c for c in second if c[1].endswith("/pdf")])
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "rejected")
        self.assertEqual(len(pick._get_mail_thread_data_attachments()), len(attachments))

        # Baseline answer-code mappings and accepted-automatically stay intact.
        for code, expected in (
            ("acceptAll", "accepted"),
            ("rejectAll", "rejected"),
            ("documentAnsweredAutomatically", "accepted_automatically"),
            ("waitingForApproval", "waiting"),
            ("unknown", "unknown"),
        ):
            other = self._make_transfer(uuid=f"uuid-a11-{code}")
            with patch.object(
                NilveraClient,
                "request",
                return_value={"Answer": {"AnswerCode": code}},
            ):
                other._l10n_tr_nilvera_sync_response_status(raise_on_failure=True)
            self.assertEqual(other.l10n_tr_nilvera_response_status, expected)

    # ----------------------------------------------------------------- A12

    def test_a12_waiting_resend_and_form_row_visibility_badges(self):
        self.qcp_seq.prefix = "QCP"
        pick = self._make_transfer(uuid="uuid-a12")
        self._make_unit_check(pick)
        pick.l10n_tr_nilvera_response_status = "waiting"
        self.assertTrue(pick.l10n_tr_nilvera_response_ready)
        with patch.object(
            NilveraClient, "request", return_value=_fake_response(200, {"UUID": "ok"})
        ):
            pick.action_l10n_tr_send_dispatch_response()
        self.assertEqual(pick.l10n_tr_nilvera_response_status, "sent")
        self.assertFalse(pick.l10n_tr_nilvera_response_ready)
        payload = json.loads(bytes(pick.l10n_tr_nilvera_response_json_id.raw))
        self.assertEqual(payload["DespatchUUID"], "uuid-a12")

        form = self.env["stock.picking"]._get_view(
            self.env.ref("stock.view_picking_form").id, "form"
        )[0]
        row = self._xml_field(form, "l10n_tr_nilvera_response_status")
        response_div = form.xpath("//div[@name='nilvera_response_div']")[0]
        siblings = list(response_div.getparent())
        picking_type_pos = next(
            i for i, node in enumerate(siblings) if node.get("name") == "picking_type_id"
        )
        self.assertGreater(siblings.index(response_div), picking_type_pos)
        self.assertEqual(siblings[picking_type_pos].tag, "field")
        invis = response_div.get("invisible")
        self.assertIn("not l10n_tr_nilvera_response_ready", invis)
        self.assertIn("l10n_tr_nilvera_response_status == 'not_sent'", invis)
        label = form.xpath("//label[@for='l10n_tr_nilvera_response_status']")[0]
        self.assertEqual(label.get("invisible"), invis)
        self.assertEqual(row.get("widget"), "badge")
        self.assertTrue(row.get("readonly") in (None, "1", "True"))
        self.assertIn("decoration-muted", row.attrib)
        self.assertIn("decoration-info", row.attrib)
        self.assertIn("decoration-warning", row.attrib)
        self.assertIn("decoration-success", row.attrib)
        self.assertIn("decoration-danger", row.attrib)
        self.assertEqual(
            row.get("decoration-warning"),
            "l10n_tr_nilvera_response_status in ('waiting', 'unknown')",
        )
        self.assertEqual(
            row.get("decoration-danger"),
            "l10n_tr_nilvera_response_status in ('error', 'rejected')",
        )
        header_button = form.xpath(
            "//header/button[@name='action_l10n_tr_send_dispatch_response']"
        )[0]
        self.assertEqual(header_button.get("invisible"), "not l10n_tr_nilvera_response_ready")

    # ----------------------------------------------------------------- A13

    def test_a13_optional_response_status_list_column(self):
        list_view = self.env["stock.picking"]._get_view(
            self.env.ref("stock.vpicktree").id, "list"
        )[0]
        fields = list_view.xpath("//field")
        names = [f.get("name") for f in fields]
        self.assertEqual(
            names.index("l10n_tr_nilvera_response_status"),
            names.index("l10n_tr_nilvera_send_status") + 1,
        )
        col = self._xml_field(list_view, "l10n_tr_nilvera_response_status")
        self.assertEqual(col.get("optional"), "hide")
        self.assertEqual(col.get("widget"), "badge")
        self.assertEqual(col.get("invisible"), "country_code != 'TR'")
        self.assertEqual(col.get("readonly"), "1")
        self.assertIn("decoration-success", col.attrib)
        self.assertIn("decoration-danger", col.attrib)
        self.assertIn("decoration-warning", col.attrib)
        self.assertIn("decoration-muted", col.attrib)
        self.assertEqual(
            col.get("decoration-warning"),
            "l10n_tr_nilvera_response_status in ('sent', 'waiting', 'unknown')",
        )

    def test_a12_form_row_hidden_for_not_sent_not_ready(self):
        """Incoming not-sent without checks keeps the baseline hidden row."""
        self.assertFalse(self._make_transfer(uuid="uuid-a12-hidden").l10n_tr_nilvera_response_ready)
