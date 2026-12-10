# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import json
from datetime import date

from odoo import Command
from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

_TPL_MODEL = "sign.template"
_DOC_MODEL = "sign.document"
_REQ_MODEL = "sign.request"
_ITEM_MODEL = "sign.item"
_VAL_MODEL = "sign.request.item.value"
_PARAM_KEY = "sign.spreadsheet_answers_folder_id"


def _make_pdf_b64(label: str) -> str:
    raw = generate_sample_contract_pdf(label)
    return base64.b64encode(raw).decode("ascii")


@tagged("post_install", "-at_install")
class TestDocumentsSpreadsheetSign(TransactionCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.role = cls.env.ref("sign.sign_item_role_default", raise_if_not_found=False) or cls.env[
            "sign.item.role"
        ].search([], limit=1)
        cls.partner_one = cls.env["res.partner"].create(
            {"name": "Clara Henderson", "email": "clara.h@example.invalid"}
        )
        cls.partner_two = cls.env["res.partner"].create(
            {"name": "David Morales", "email": "david.m@example.invalid"}
        )

        item_types = cls.env["sign.item.type"]
        cls.type_text = item_types.search(
            [("item_type", "=", "text")], limit=1
        ) or item_types.create({"name": "Full Name", "item_type": "text"})
        cls.type_check = item_types.search(
            [("item_type", "=", "checkbox")], limit=1
        ) or item_types.create({"name": "Accepted Terms", "item_type": "checkbox"})
        cls.type_sel = item_types.search(
            [("item_type", "=", "selection")], limit=1
        ) or item_types.create({"name": "Department", "item_type": "selection"})
        cls.type_init = item_types.search(
            [("item_type", "=", "initial")], limit=1
        ) or item_types.create({"name": "Initials", "item_type": "initial"})
        cls.type_sig = item_types.search(
            [("item_type", "=", "signature")], limit=1
        ) or item_types.create({"name": "Signature", "item_type": "signature"})

        cls.opt_ops = cls.env["sign.item.option"].create({"value": "Operations"})
        cls.opt_eng = cls.env["sign.item.option"].create({"value": "Engineering"})

        cls.template_a = cls.env[_TPL_MODEL].create({"name": "Vendor NDA E2b"})
        doc_a1 = cls.env[_DOC_MODEL].create_from_attachment_data(
            {"name": "Agreement.pdf", "datas": _make_pdf_b64("Agreement")},
            cls.template_a.id,
            sequence=1,
        )
        doc_a2 = cls.env[_DOC_MODEL].create_from_attachment_data(
            {"name": "Appendix.pdf", "datas": _make_pdf_b64("Appendix")},
            cls.template_a.id,
            sequence=2,
        )
        cls.doc_a1 = doc_a1
        cls.doc_a2 = doc_a2

        cls.field_init_1 = cls.env[_ITEM_MODEL].create(
            {
                "document_id": doc_a1.id,
                "type_id": cls.type_init.id,
                "responsible_id": cls.role.id,
                "name": "Initial P1",
                "page": 1,
                "posX": 0.1,
                "posY": 0.1,
                "width": 0.08,
                "height": 0.03,
            }
        )
        cls.field_init_2 = cls.env[_ITEM_MODEL].create(
            {
                "document_id": doc_a1.id,
                "type_id": cls.type_init.id,
                "responsible_id": cls.role.id,
                "name": "Initial P1b",
                "page": 1,
                "posX": 0.2,
                "posY": 0.15,
                "width": 0.08,
                "height": 0.03,
            }
        )
        cls.field_text = cls.env[_ITEM_MODEL].create(
            {
                "document_id": doc_a1.id,
                "type_id": cls.type_text.id,
                "responsible_id": cls.role.id,
                "name": "Company Title",
                "page": 1,
                "posX": 0.1,
                "posY": 0.3,
                "width": 0.18,
                "height": 0.03,
            }
        )
        cls.field_check = cls.env[_ITEM_MODEL].create(
            {
                "document_id": doc_a1.id,
                "type_id": cls.type_check.id,
                "responsible_id": cls.role.id,
                "name": "GDPR Opt-in",
                "page": 1,
                "posX": 0.1,
                "posY": 0.4,
                "width": 0.02,
                "height": 0.02,
            }
        )
        cls.field_sel = cls.env[_ITEM_MODEL].create(
            {
                "document_id": doc_a1.id,
                "type_id": cls.type_sel.id,
                "responsible_id": cls.role.id,
                "name": "Team",
                "option_ids": [Command.set([cls.opt_ops.id, cls.opt_eng.id])],
                "page": 1,
                "posX": 0.1,
                "posY": 0.5,
                "width": 0.18,
                "height": 0.03,
            }
        )
        cls.field_sig = cls.env[_ITEM_MODEL].create(
            {
                "document_id": doc_a1.id,
                "type_id": cls.type_sig.id,
                "responsible_id": cls.role.id,
                "name": "Authorized Signature",
                "page": 1,
                "posX": 0.1,
                "posY": 0.7,
                "width": 0.2,
                "height": 0.05,
            }
        )
        cls.template_b = cls.env[_TPL_MODEL].create({"name": "Other Policy E2b"})
        cls.env[_DOC_MODEL].create_from_attachment_data(
            {"name": "Policy.pdf", "datas": _make_pdf_b64("Policy")},
            cls.template_b.id,
            sequence=1,
        )

    def _create_signed_request(
        self, partner, signing_day: date, fill_second_initial: bool, checked: str, opt
    ):
        req = (
            self.env[_REQ_MODEL]
            .with_context(no_sign_mail=True)
            .create(
                {
                    "template_id": self.template_a.id,
                    "reference": f"NDA - {partner.name}",
                    "state": "signed",
                    "request_item_ids": [
                        Command.create(
                            {
                                "role_id": self.role.id,
                                "partner_id": partner.id,
                                "state": "completed",
                                "signing_date": signing_day,
                            }
                        )
                    ],
                }
            )
        )
        ri = req.request_item_ids[0]
        rows = [
            (self.field_init_1, "data:image/png;base64,AA=="),
            (self.field_text, "Director"),
            (self.field_check, checked),
            (self.field_sel, str(opt.id)),
            (self.field_sig, "data:image/png;base64,BB=="),
        ]
        if fill_second_initial:
            rows.append((self.field_init_2, "data:image/png;base64,CC=="))
        for item, val in rows:
            self.env[_VAL_MODEL].create(
                {"sign_request_item_id": ri.id, "sign_item_id": item.id, "value": val}
            )
        return req

    def test_a9_export_multi_sheet_layout_and_validations(self) -> None:
        mod = (
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "=", "documents_spreadsheet_sign")])
        )
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.application)

        req_older = self._create_signed_request(
            self.partner_one, date(2026, 10, 1), True, "on", self.opt_ops
        )
        req_newer = self._create_signed_request(
            self.partner_two, date(2026, 11, 15), True, "", self.opt_eng
        )
        req_pending = (
            self.env[_REQ_MODEL]
            .with_context(no_sign_mail=True)
            .create(
                {
                    "template_id": self.template_a.id,
                    "reference": "NDA Pending",
                    "state": "sent",
                    "request_item_ids": [
                        Command.create({"role_id": self.role.id, "partner_id": self.partner_one.id})
                    ],
                }
            )
        )
        req_other = (
            self.env[_REQ_MODEL]
            .with_context(no_sign_mail=True)
            .create(
                {
                    "template_id": self.template_b.id,
                    "reference": "Policy Signed",
                    "state": "signed",
                    "request_item_ids": [
                        Command.create({"role_id": self.role.id, "partner_id": self.partner_one.id})
                    ],
                }
            )
        )

        # Validation guards: mixed templates & unsigned only
        with self.assertRaises(UserError):
            (req_older | req_other).action_open_selected_requests_spreadsheet()
        with self.assertRaises(UserError):
            req_pending.action_open_selected_requests_spreadsheet()

        # Editor payload exposes signed_count
        editor_info = self.template_a.get_template_items_roles_info()
        self.assertEqual(editor_info["signed_count"], 2)

        # Template export collapses fully filled initials into single column, newest first
        act = self.template_a.action_sign_template_open_linked_spreadsheet()
        self.assertEqual(act["tag"], "action_open_spreadsheet")
        sheet_doc = self.env["documents.document"].browse(act["params"]["spreadsheet_id"])
        self.assertFalse(sheet_doc.owner_id)
        folder_id = int(self.env["ir.config_parameter"].sudo().get_str(_PARAM_KEY, "0"))
        self.assertEqual(sheet_doc.folder_id.id, folder_id)
        data = json.loads(sheet_doc.spreadsheet_data)
        self.assertEqual(len(data["sheets"]), 2)
        first = data["sheets"][0]
        self.assertEqual(first["panes"]["ySplit"], 1)
        self.assertEqual(first["cells"]["A1"], "Timestamp")
        self.assertEqual(first["cells"]["B1"], "Signer")
        self.assertEqual(first["cells"]["C1"], "Initials")
        self.assertEqual(first["cells"]["B2"], "David Morales")
        self.assertEqual(first["cells"]["B3"], "Clara Henderson")
        self.assertEqual(first["cells"]["E2"], "FALSE")
        self.assertEqual(first["cells"]["E3"], "TRUE")
        self.assertEqual(first["cells"]["F2"], "Engineering")
        self.assertEqual(first["cells"]["F3"], "Operations")
        self.assertEqual(first["cells"]["G2"], "Signed")
        self.assertTrue(
            any(rule["criterion"]["type"] == "isBoolean" for rule in first["dataValidationRules"])
        )

        # Archiving destination folder automatically restores it on subsequent export
        sheet_doc.folder_id.action_archive()
        self.assertFalse(sheet_doc.folder_id.active)
        req_partial = self._create_signed_request(
            self.partner_one, date(2026, 12, 1), False, "on", self.opt_ops
        )
        sel_act = (req_partial | req_newer).action_open_selected_requests_spreadsheet()
        sheet_doc.folder_id.invalidate_recordset(["active"])
        self.assertTrue(sheet_doc.folder_id.active)
        partial_doc = self.env["documents.document"].browse(sel_act["params"]["spreadsheet_id"])
        partial_sheet = json.loads(partial_doc.spreadsheet_data)["sheets"][0]
        self.assertIn("(Page 1)", partial_sheet["cells"]["C1"])
        self.assertIn("(Page 1)", partial_sheet["cells"]["D1"])
