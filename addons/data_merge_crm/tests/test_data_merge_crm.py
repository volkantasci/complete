# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDataMergeCrm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cfg = cls.env.ref("data_merge_crm.data_merge_model_crm_lead")

    def test_auto_install_with_crm(self):
        modules = self.env["ir.module.module"].sudo()
        for name in ("data_merge", "crm", "data_merge_crm"):
            mod = modules.search([("name", "=", name)], limit=1)
            self.assertEqual(mod.state, "installed")
        self.assertEqual(self.cfg.res_model_name, "crm.lead")
        self.assertEqual(
            sorted(self.cfg.rule_ids.mapped("field_id.name")), ["email_from", "name", "phone"]
        )

    def test_crm_lead_duplicates_and_native_merge(self):
        Lead = self.env["crm.lead"]
        lead_a = Lead.create(
            {
                "name": "ZX-CRM Dedup Opportunity",
                "email_from": "zx.crm.dedup@example.test",
                "phone": "+1 415 555 0199",
                "description": "First notes",
            }
        )
        lead_b = Lead.create(
            {
                "name": "ZX-CRM Dedup Opportunity",
                "email_from": "zx.crm.dedup@example.test",
                "phone": "+1 415 555 0199",
                "description": "Second notes",
            }
        )
        self.cfg.write({"domain": f"[('id', 'in', {[lead_a.id, lead_b.id]})]"})
        self.cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", self.cfg.id)])
        self.assertEqual(len(grp), 1)
        self.assertEqual(set(grp.record_ids.mapped("res_id")), {lead_a.id, lead_b.id})
        master_row = grp.record_ids.filtered("is_master")
        expected_head = grp._get_elect_master_method()(lead_a | lead_b)
        self.assertEqual(master_row.res_id, expected_head.id)
        source_id = lead_b.id if expected_head.id == lead_a.id else lead_a.id

        outcome = grp.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        self.assertEqual(Lead.search_count([("id", "in", [lead_a.id, lead_b.id])]), 1)
        master = Lead.browse(expected_head.id)
        self.assertTrue(master.exists())
        # CRM native merge concatenates descriptions, moves dependences and logs a summary.
        self.assertIn("First notes", master.description or "")
        self.assertIn("Second notes", master.description or "")
        self.assertTrue(master.message_ids)
        self.assertFalse(Lead.browse(source_id).exists())
        self.assertFalse(grp.exists())

    def test_manual_deduplicates_action_on_leads(self):
        Lead = self.env["crm.lead"]
        l1 = Lead.create({"name": "ZX-Manual Lead", "email_from": "zx.manual@example.test"})
        l2 = Lead.create({"name": "ZX-Manual Lead", "email_from": "zx.manual@example.test"})
        action = self.env["data_merge.record"].action_deduplicates(l1 | l2)
        self.assertEqual(action["res_model"], "data_merge.record")
        rows = self.env["data_merge.record"].search(action["domain"])
        self.assertEqual(set(rows.mapped("res_id")), {l1.id, l2.id})
        rows.action_validate_merge()
        self.assertEqual(Lead.search_count([("id", "in", [l1.id, l2.id])]), 1)
