# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDataMergeProject(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cfg = cls.env.ref("data_merge_project.data_merge_model_project_task")
        cls.project = cls.env["project.project"].create({"name": "ZX Merge Project"})

    def test_auto_install_with_project(self):
        modules = self.env["ir.module.module"].sudo()
        for name in ("data_merge", "project", "data_merge_project"):
            mod = modules.search([("name", "=", name)], limit=1)
            self.assertEqual(mod.state, "installed")
        self.assertEqual(self.cfg.res_model_name, "project.task")
        self.assertEqual(self.cfg.rule_ids.mapped("field_id.name"), ["name"])

    def test_task_duplicates_merge_and_chatter_link(self):
        Task = self.env["project.task"]
        t1 = Task.create({"name": "ZX-Setup staging", "project_id": self.project.id})
        t2 = Task.create({"name": "ZX-Setup staging", "project_id": self.project.id})
        self.cfg.write({"domain": f"[('id', 'in', {[t1.id, t2.id]})]"})
        self.cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", self.cfg.id)])
        self.assertEqual(len(grp), 1)
        self.assertEqual(set(grp.record_ids.mapped("res_id")), {t1.id, t2.id})
        master_row = grp.record_ids.filtered("is_master")
        master_id = master_row.res_id
        source_id = t2.id if master_id == t1.id else t1.id
        self.assertEqual(master_id, min(t1.id, t2.id))

        outcome = grp.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        master = Task.browse(master_id)
        self.assertTrue(master.active)
        self.assertFalse(Task.browse(source_id).active)
        # Master chatter logs the merge with a link to the archived task.
        body = " ".join(master.message_ids.mapped("body"))
        self.assertIn("Merged duplicate entry", body)
        self.assertIn(f"/odoo/project.task/{source_id}", body)
        self.assertFalse(grp.exists())

    def test_manual_deduplicates_action_on_tasks(self):
        Task = self.env["project.task"]
        t1 = Task.create({"name": "ZX-Manual task", "project_id": self.project.id})
        t2 = Task.create({"name": "ZX-Manual task", "project_id": self.project.id})
        action = self.env["data_merge.record"].action_deduplicates(t1 | t2)
        self.assertEqual(action["res_model"], "data_merge.record")
        rows = self.env["data_merge.record"].search(action["domain"])
        self.assertEqual(set(rows.mapped("res_id")), {t1.id, t2.id})
        rows.action_validate_merge()
        self.assertEqual(Task.search_count([("id", "in", [t1.id, t2.id])]), 1)
