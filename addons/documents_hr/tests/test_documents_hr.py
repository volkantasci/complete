# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHubDocumentsHr(TransactionCase):
    def test_employee_folders_subfolders_rename_move_and_isolation(self):
        company = self.env.company
        self.assertTrue(company.documents_hr_group_id)
        self.assertTrue(company.documents_employee_folder_id)
        self.assertEqual(company.documents_employee_folder_id.access_internal, "none")

        user_a = self.env["res.users"].create(
            {
                "name": "Alice Worker E2",
                "login": "alice_worker_e2",
                "email": "alice.e2@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        user_b = self.env["res.users"].create(
            {
                "name": "Bob Worker E2",
                "login": "bob_worker_e2",
                "email": "bob.e2@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        company.write({"employee_subfolders": "Onboarding, Reviews"})
        emp_a = self.env["hr.employee"].create({"name": "Alice Worker E2", "user_id": user_a.id})
        emp_b = self.env["hr.employee"].create({"name": "Bob Worker E2", "user_id": user_b.id})
        folder_a = emp_a.hr_employee_folder_id
        self.assertTrue(folder_a)
        self.assertEqual(folder_a.access_internal, "none")
        self.assertEqual(folder_a.access_via_link, "none")
        sub_names = set(
            self.env["documents.document"]
            .search([("folder_id", "=", folder_a.id), ("type", "=", "folder")])
            .mapped("name")
        )
        self.assertTrue({"Onboarding", "Reviews"}.issubset(sub_names))

        # Populate Onboarding so dropping it from company setting keeps non-empty subfolder
        onboard = self.env["documents.document"].search(
            [("folder_id", "=", folder_a.id), ("name", "=", "Onboarding")], limit=1
        )
        self.env["documents.document"].create(
            {"name": "handbook_ack.pdf", "type": "binary", "folder_id": onboard.id}
        )
        company.write({"employee_subfolders": "Contracts"})
        after_names = set(
            self.env["documents.document"]
            .search([("folder_id", "=", folder_a.id), ("type", "=", "folder")])
            .mapped("name")
        )
        self.assertIn("Onboarding", after_names)
        self.assertIn("Contracts", after_names)
        self.assertNotIn("Reviews", after_names)

        # Contract/version attachment receives Contracts (HR) tag
        version = emp_a.version_ids[:1]
        if version:
            v_att = self.env["ir.attachment"].create(
                {
                    "name": "signed_offer.pdf",
                    "type": "binary",
                    "raw": b"%PDF-1.4\n%%EOF\n",
                    "mimetype": "application/pdf",
                    "res_model": "hr.version",
                    "res_id": version.id,
                }
            )
            v_doc = self.env["documents.document"].search(
                [("attachment_id", "=", v_att.id)], limit=1
            )
            self.assertEqual(v_doc.folder_id, folder_a)
            self.assertIn(self.env.ref("documents_hr.documents_hr_tag_contracts"), v_doc.tag_ids)
            self.assertGreaterEqual(emp_a._get_document_counts()[emp_a.id], 2)

        # Single employee rename updates folder name
        emp_a.write({"name": "Alice Updated E2"})
        self.assertEqual(folder_a.name, "Alice Updated E2")

        # Deleting employee folder or root ancestor is forbidden
        with self.assertRaises(UserError):
            folder_a.unlink()
        with self.assertRaises(UserError):
            company.documents_employee_folder_id.unlink()

        # Non-HR user cannot open colleague's folder
        with self.assertRaises(AccessError):
            emp_b.with_user(user_a).action_open_documents()
        with self.assertRaises(AccessError):
            self.env["documents.document"].with_user(user_a).get_workspace_data(
                folder_key=emp_b.hr_employee_folder_id.id
            )
        own_act = emp_a.with_user(user_a).action_open_documents()
        self.assertEqual(own_act["context"]["search_default_no_shortcuts"], 1)

    def test_r10_employee_document_count_reachable_folders_and_binding(self):
        company = self.env.company
        emp = self.env["hr.employee"].create({"name": "R10 Count Employee"})
        root = emp.hr_employee_folder_id
        self.assertTrue(root)
        # New employee folders carry the employee record binding.
        self.assertEqual(root.res_model, "hr.employee")
        self.assertEqual(root.res_id, emp.id)

        readable_sub = self.env["documents.document"].create(
            {
                "name": "R10 Readable",
                "type": "folder",
                "folder_id": root.id,
                "access_internal": "view",
            }
        )
        private_sub = self.env["documents.document"].create(
            {
                "name": "R10 Private",
                "type": "folder",
                "folder_id": readable_sub.id,
                "access_internal": "none",
                "access_via_link": "none",
            }
        )
        private_child = self.env["documents.document"].create(
            {
                "name": "R10 Private Child",
                "type": "folder",
                "folder_id": private_sub.id,
                "access_internal": "none",
                "access_via_link": "none",
            }
        )
        for folder in (root, readable_sub, private_sub, private_child):
            self.env["documents.document"].create(
                {
                    "name": f"r10_{folder.id}.txt",
                    "type": "binary",
                    "folder_id": folder.id,
                    "access_internal": "view",
                    "access_via_link": "none",
                    "raw": b"r10",
                }
            )
        # An HR user can read the employee folder field and the readable root, but the
        # private branch is neither counted nor traversed for them.
        hr_user = self.env["res.users"].create(
            {
                "name": "R10 HR Reader",
                "login": "r10_docs_hr_reader",
                "email": "r10.hr.reader@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("hr.group_hr_user").id,
                        ]
                    )
                ],
            }
        )
        root.write({"access_internal": "view"})
        readable_sub.write({"access_internal": "view"})
        hr_counts = emp.with_user(hr_user)._get_document_counts()
        self.assertEqual(hr_counts[emp.id], 2)
        # A Documents Administrator with HR access sees and counts every folder in the
        # sub-tree, including the private branch.
        manager = self.env["res.users"].create(
            {
                "name": "R10 Docs Manager",
                "login": "r10_docs_manager",
                "email": "r10.manager@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("hr.group_hr_user").id,
                            self.env.ref("documents.group_documents_manager").id,
                        ]
                    )
                ],
            }
        )
        self.assertEqual(emp.with_user(manager)._get_document_counts()[emp.id], 4)
        # A regular internal user who cannot read the employee folder field gets no count.
        other = self.env["res.users"].create(
            {
                "name": "R10 Other",
                "login": "r10_docs_other",
                "email": "r10.other@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        self.assertEqual(emp.with_user(other)._get_document_counts()[emp.id], 0)
