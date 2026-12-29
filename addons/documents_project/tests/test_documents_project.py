# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged

PLAN_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@tagged("post_install", "-at_install")
class TestDocumentsProject(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.root_folder = cls.env.ref("documents_project.document_project_folder")
        cls.customer = cls.env["res.partner"].create({"name": "Bosphorus Grid Co"})
        group_user = cls.env.ref("base.group_user")
        cls.member_user = cls.env["res.users"].create(
            {
                "name": "Site Planner E2",
                "login": "site_planner_doc_e2",
                "email": "site.planner@example.test",
                "group_ids": [Command.set([group_user.id])],
            }
        )

    def test_root_folder_guards_and_embedded_actions(self):
        with self.assertRaises(UserError):
            self.root_folder.write({"active": False})
        with self.assertRaises(UserError):
            self.root_folder.unlink()
        with self.assertRaises(ValidationError):
            self.root_folder.write({"company_id": self.env.company.id})

        self.assertTrue(
            self.env.ref("documents_project.project_embedded_action_documents").exists()
        )
        self.assertTrue(
            self.env.ref("documents_project.project_embedded_action_documents_dashboard").exists()
        )
        self.assertTrue(self.env.ref("documents.documents_tag_validated").exists())

    def test_project_folder_lifecycle_tasks_acl_and_copy(self):
        project = self.env["project.project"].create(
            {
                "name": "Solar Roof Phase 1",
                "partner_id": self.customer.id,
                "privacy_visibility": "employees",
            }
        )
        folder = project.documents_folder_id
        self.assertTrue(folder)
        self.assertEqual(folder.folder_id, self.env.company.documents_project_folder_id)
        self.assertEqual(folder.access_internal, "edit")

        with self.assertRaises(UserError):
            folder.unlink()

        task = self.env["project.task"].create(
            {"name": "Inverter Mounting", "project_id": project.id}
        )
        task_att = self.env["ir.attachment"].create(
            {
                "name": "wiring_layout.pdf",
                "raw": PLAN_PDF,
                "mimetype": "application/pdf",
                "res_model": "project.task",
                "res_id": task.id,
            }
        )
        task_doc = self.env["documents.document"].search([("attachment_id", "=", task_att.id)])
        self.assertEqual(task_doc.folder_id, folder)
        self.assertEqual(task_att.get_documents_operation_add_destination(), folder.id)

        project.invalidate_recordset(["document_count"])
        self.assertEqual(project.document_count, 1)

        inbox = self.env.ref("documents.document_inbox_folder")
        stray_att = self.env["ir.attachment"].create(
            {"name": "site_photo.pdf", "raw": PLAN_PDF, "mimetype": "application/pdf"}
        )
        stray_doc = self.env["documents.document"].create(
            {
                "name": "site_photo.pdf",
                "type": "binary",
                "attachment_id": stray_att.id,
                "folder_id": inbox.id,
            }
        )
        stray_doc.write({"folder_id": folder.id})
        self.assertEqual(stray_doc.partner_id, self.customer)

        project.write(
            {
                "privacy_visibility": "followers",
                "allowed_internal_user_ids": [Command.set([self.member_user.id])],
            }
        )
        folder.invalidate_recordset(["access_internal", "access_ids"])
        self.assertEqual(folder.access_internal, "none")
        self.assertIn(
            self.member_user.partner_id,
            folder.access_ids.filtered(lambda g: g.role == "edit").mapped("partner_id"),
        )
        project.write({"allowed_internal_user_ids": [Command.clear()]})
        folder.invalidate_recordset(["access_ids"])
        self.assertNotIn(self.member_user.partner_id, folder.access_ids.mapped("partner_id"))

        subfolder = self.env["documents.document"].create(
            {"name": "Permits", "type": "folder", "folder_id": folder.id}
        )
        permit_att = (
            self.env["ir.attachment"]
            .with_context(no_document=True)
            .create(
                {
                    "name": "city_permit.pdf",
                    "raw": PLAN_PDF,
                    "mimetype": "application/pdf",
                    "res_model": "project.project",
                    "res_id": project.id,
                }
            )
        )
        self.env["documents.document"].with_context(no_document=True).create(
            {
                "name": "city_permit.pdf",
                "type": "binary",
                "attachment_id": permit_att.id,
                "folder_id": subfolder.id,
                "res_model": "project.project",
                "res_id": project.id,
            }
        )

        cloned_project = project.copy({"name": "Solar Roof Phase 2"})
        self.assertTrue(cloned_project.documents_folder_id)
        self.assertNotEqual(cloned_project.documents_folder_id, folder)
        cloned_sub = self.env["documents.document"].search(
            [
                ("folder_id", "=", cloned_project.documents_folder_id.id),
                ("type", "=", "folder"),
                ("name", "=", "Permits"),
            ]
        )
        self.assertEqual(len(cloned_sub), 1)
        cloned_permit = self.env["documents.document"].search(
            [("folder_id", "=", cloned_sub.id), ("name", "=", "city_permit.pdf")]
        )
        self.assertEqual(cloned_permit.res_model, "project.project")
        self.assertEqual(cloned_permit.res_id, cloned_project.id)

        other_company = self.env["res.company"].create({"name": "Aegean Solar Ltd"})
        foreign_folder = self.env["documents.document"].create(
            {
                "name": "Foreign Workspace",
                "type": "folder",
                "company_id": other_company.id,
            }
        )
        with self.assertRaises(ValidationError):
            cloned_project.write({"documents_folder_id": foreign_folder.id})

        old_folder_id = cloned_project.documents_folder_id.id
        cloned_project.unlink()
        archived = (
            self.env["documents.document"].with_context(active_test=False).browse(old_folder_id)
        )
        self.assertFalse(archived.active)

    def test_post_init_provisions_folders_for_preexisting_projects(self) -> None:
        from odoo.addons.documents_project import _documents_project_post_init

        proj_env = self.env["project.project"].with_context(no_create_folder=True)
        legacy_active = proj_env.create({"name": "Legacy Grid Migration"})
        legacy_archived = proj_env.create({"name": "Legacy Substation Audit", "active": False})
        self.assertFalse(legacy_active.documents_folder_id)
        self.assertFalse(legacy_archived.documents_folder_id)

        _documents_project_post_init(self.env)
        legacy_active.invalidate_recordset(["documents_folder_id"])
        legacy_archived.invalidate_recordset(["documents_folder_id"])
        expected_parent = self.env.company.documents_project_folder_id
        self.assertEqual(legacy_active.documents_folder_id.folder_id, expected_parent)
        self.assertEqual(legacy_archived.documents_folder_id.folder_id, expected_parent)
        for pinned in self.root_folder.pinned_action_ids:
            self.assertIn(pinned, legacy_active.documents_folder_id.pinned_action_ids)

        att = self.env["ir.attachment"].create(
            {
                "name": "legacy_blueprint.pdf",
                "raw": PLAN_PDF,
                "mimetype": "application/pdf",
                "res_model": "project.project",
                "res_id": legacy_active.id,
            }
        )
        synced = self.env["documents.document"].search([("attachment_id", "=", att.id)])
        self.assertEqual(synced.folder_id, legacy_active.documents_folder_id)
        legacy_active.invalidate_recordset(["document_count"])
        self.assertEqual(legacy_active.document_count, 1)

        second_legacy = proj_env.create({"name": "Legacy Pipeline Retrofit"})
        self.assertFalse(second_legacy.documents_folder_id)
        self.env["project.project"]._create_missing_folders()
        second_legacy.invalidate_recordset(["documents_folder_id"])
        self.assertEqual(second_legacy.documents_folder_id.folder_id, expected_parent)

    def test_r13_folder_creation_setting_lifecycle_and_entry_points(self):
        from lxml import etree

        # System parameter disables folder creation on project create.
        params = self.env["ir.config_parameter"].sudo()
        params.set_bool("documents_project.disable_folder_creation", True)
        try:
            disabled_project = self.env["project.project"].create(
                {"name": "R13 Disabled Folder"}
            )
            self.assertFalse(disabled_project.documents_folder_id)
        finally:
            params.set_bool("documents_project.disable_folder_creation", False)
        # With the parameter unset and no suppression context a folder is created and
        # bound to the project record.
        project = self.env["project.project"].create({"name": "R13 Bound Folder"})
        folder = project.documents_folder_id
        self.assertTrue(folder)
        self.assertEqual(folder.res_model, "project.project")
        self.assertEqual(folder.res_id, project.id)
        # Clearing the folder and updating the project does not recreate it.
        project.write({"documents_folder_id": False})
        project.write({"name": "R13 Bound Folder Renamed"})
        project.invalidate_recordset(["documents_folder_id"])
        self.assertFalse(project.documents_folder_id)
        # Context suppression skips folder creation on create and copy.
        suppressed = (
            self.env["project.project"]
            .with_context(no_create_folder=True)
            .create({"name": "R13 Suppressed Folder"})
        )
        self.assertFalse(suppressed.documents_folder_id)
        source = self.env["project.project"].create({"name": "R13 Copy Source"})
        self.assertTrue(source.documents_folder_id)
        suppressed_copy = source.with_context(no_create_folder=True).copy(
            {"name": "R13 Suppressed Copy"}
        )
        self.assertFalse(suppressed_copy.documents_folder_id)
        copied = source.copy({"name": "R13 Copy"})
        self.assertTrue(copied.documents_folder_id)
        self.assertNotEqual(copied.documents_folder_id, source.documents_folder_id)
        self.assertEqual(copied.documents_folder_id.res_model, "project.project")
        self.assertEqual(copied.documents_folder_id.res_id, copied.id)
        # A copy of a project without a folder does not get one either.
        no_folder_copy = suppressed.copy({"name": "R13 Copy Without Folder"})
        self.assertFalse(no_folder_copy.documents_folder_id)
        # Embedded documents actions restrict their records to projects with a folder.
        for xmlid in (
            "documents_project.project_embedded_action_documents",
            "documents_project.project_embedded_action_documents_dashboard",
        ):
            action = self.env.ref(xmlid)
            self.assertIn(("documents_folder_id", "!=", False), action.domain and [
                tuple(part) if isinstance(part, (list, tuple)) else part
                for part in eval(action.domain)
            ])
        # Form and card views hide the Documents entry when there is no folder or no
        # permission; the smart button also requires documents.
        form_view = self.env["project.project"].get_view(
            self.env.ref("project.edit_project").id, "form"
        )
        form_arch = etree.fromstring(form_view["arch"])
        button = form_arch.xpath("//button[@name='action_open_documents']")[0]
        invisible = button.get("invisible")
        self.assertIn("not documents_folder_id", invisible)
        self.assertIn("documents_folder_user_permission == 'none'", invisible)
        self.assertIn("document_count == 0", invisible)
        card_view = self.env["project.project"].get_view(
            self.env.ref("project.view_project_card").id, "kanban"
        )
        self.assertIn("documents_folder_id.raw_value", card_view["arch"])
        # Attachment add-to-documents destination is the project folder when present,
        # otherwise the user's My Drive fallback.
        att = self.env["ir.attachment"].create(
            {
                "name": "r13_plan.pdf",
                "raw": PLAN_PDF,
                "mimetype": "application/pdf",
                "res_model": "project.project",
                "res_id": source.id,
            }
        )
        self.assertEqual(
            att.get_documents_operation_add_destination(), source.documents_folder_id.id
        )
        no_folder_att = self.env["ir.attachment"].create(
            {
                "name": "r13_plan_no_folder.pdf",
                "raw": PLAN_PDF,
                "mimetype": "application/pdf",
                "res_model": "project.project",
                "res_id": suppressed.id,
            }
        )
        self.assertEqual(no_folder_att.get_documents_operation_add_destination(), "MY")
