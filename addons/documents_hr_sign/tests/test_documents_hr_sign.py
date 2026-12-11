# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import Command
from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDocumentsHrSign(TransactionCase):
    def test_embedded_action_protected_tag_and_private_archival(self):
        direct_action = self.env.ref("documents_sign.ir_actions_server_create_sign_template_direct")
        main_emp_folder = self.env.company.documents_employee_folder_id
        self.assertTrue(main_emp_folder)
        self.assertIn(
            direct_action,
            main_emp_folder.pinned_action_ids,
            "Post-init hook must pin direct Sign action on Employees folder",
        )

        new_comp = self.env["res.company"].create({"name": "Nordic Branch E4"})
        new_comp._generate_missing_documents_hr_groups()
        new_comp._generate_employee_documents_main_folders()
        self.assertTrue(new_comp.documents_employee_folder_id)
        self.assertIn(
            direct_action,
            new_comp.documents_employee_folder_id.pinned_action_ids,
            "New company Employees folder must pin direct Sign action",
        )

        sig_tag = self.env.ref("documents_hr_sign.document_tag_signature_request")
        with self.assertRaises(UserError):
            sig_tag.unlink()

        emp_user = self.env["res.users"].create(
            {
                "name": "Nora Hayes E4",
                "login": "nora_hayes_doc_e4",
                "email": "nora.hayes.e4@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        emp = self.env["hr.employee"].create(
            {
                "name": "Nora Hayes E4",
                "user_id": emp_user.id,
                "work_email": "nora.hayes.e4@example.com",
            }
        )
        sign_root = self.env.ref("documents_sign.document_sign_folder")
        b64 = base64.b64encode(generate_sample_contract_pdf("Confidentiality E4")).decode("ascii")
        res = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Confidentiality E4.pdf", "datas": b64}], name="Confidentiality E4"
        )
        tpl = self.env["sign.template"].browse(res["id"])
        tpl.write({"folder_id": sign_root.id})
        role = self.env.ref("hr_sign.sign_item_role_employee_signatory")
        self.env["sign.item"].create(
            {
                "document_id": tpl.document_ids[:1].id,
                "type_id": self.env.ref("sign.sign_item_type_text").id,
                "responsible_id": role.id,
                "page": 1,
                "posX": 0.2,
                "posY": 0.7,
                "width": 0.2,
                "height": 0.05,
                "required": False,
            }
        )
        sign_root_before = (
            self.env["documents.document"]
            .sudo()
            .search_count([("folder_id", "=", sign_root.id), ("type", "!=", "folder")])
        )
        req = (
            self.env["sign.request"]
            .with_context(no_sign_mail=True)
            .create(
                {
                    "template_id": tpl.id,
                    "reference": "Confidentiality E4",
                    "reference_doc": f"hr.employee,{emp.id}",
                    "request_item_ids": [
                        Command.create({"role_id": role.id, "partner_id": emp_user.partner_id.id})
                    ],
                }
            )
        )
        self.assertFalse(req._check_create_documents())
        req.request_item_ids[:1]._sign({})
        self.assertEqual(req.state, "signed")

        # Zero duplicate archived inside generic Sign root folder
        sign_root_after = (
            self.env["documents.document"]
            .sudo()
            .search_count([("folder_id", "=", sign_root.id), ("type", "!=", "folder")])
        )
        self.assertEqual(sign_root_after, sign_root_before)

        archived = (
            self.env["documents.document"]
            .sudo()
            .search(
                [
                    ("folder_id", "=", emp.hr_employee_folder_id.id),
                    ("res_model", "=", "hr.employee"),
                    ("res_id", "=", emp.id),
                    ("type", "!=", "folder"),
                ]
            )
        )
        self.assertTrue(archived)
        for doc in archived:
            self.assertIn(sig_tag, doc.tag_ids)
            self.assertEqual(doc.owner_id, emp_user)
            self.assertEqual(doc.access_internal, "none")
            self.assertEqual(doc.access_via_link, "view")
            self.assertFalse(doc.access_ids)
            self.assertIn(emp.name, doc.name)

        # Replay archival is strictly idempotent
        count_once = len(archived)
        req._archive_completed_hr_documents()
        count_twice = (
            self.env["documents.document"]
            .sudo()
            .search_count(
                [
                    ("folder_id", "=", emp.hr_employee_folder_id.id),
                    ("res_model", "=", "hr.employee"),
                    ("res_id", "=", emp.id),
                    ("type", "!=", "folder"),
                ]
            )
        )
        self.assertEqual(count_twice, count_once)
