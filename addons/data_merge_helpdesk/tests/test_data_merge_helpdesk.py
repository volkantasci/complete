# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDataMergeHelpdesk(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cfg = cls.env.ref("data_merge_helpdesk.data_merge_model_helpdesk_ticket")
        cls.team = cls.env["helpdesk.team"].create({"name": "ZX Merge Desk"})

    def test_auto_install_with_helpdesk(self):
        modules = self.env["ir.module.module"].sudo()
        for name in ("data_merge", "helpdesk", "data_merge_helpdesk"):
            mod = modules.search([("name", "=", name)], limit=1)
            self.assertEqual(mod.state, "installed")
        self.assertEqual(self.cfg.res_model_name, "helpdesk.ticket")
        self.assertEqual(
            sorted(self.cfg.rule_ids.mapped("field_id.name")),
            ["name", "partner_email", "partner_phone"],
        )

    def test_ticket_duplicates_and_merge(self):
        Ticket = self.env["helpdesk.ticket"]
        t1 = Ticket.create(
            {
                "name": "ZX-Cannot login to portal",
                "team_id": self.team.id,
                "partner_email": "zx.ticket@example.test",
                "partner_phone": "+1 415 555 0101",
            }
        )
        t2 = Ticket.create(
            {
                "name": "ZX-Cannot login to portal",
                "team_id": self.team.id,
                "partner_email": "zx.ticket@example.test",
                "partner_phone": "+1 415 555 0101",
            }
        )
        self.cfg.write({"domain": f"[('id', 'in', {[t1.id, t2.id]})]"})
        self.cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", self.cfg.id)])
        self.assertEqual(len(grp), 1)
        self.assertEqual(set(grp.record_ids.mapped("res_id")), {t1.id, t2.id})

        master_row = grp.record_ids.filtered("is_master")
        master_id = master_row.res_id
        source_row = grp.record_ids.filtered(lambda r: not r.is_master)
        preview = grp.get_merge_preview(source_row.id)
        matched = {r["field"] for r in preview["deduplication_rule_mapping"] if r["matched"]}
        self.assertTrue({"name", "partner_email", "partner_phone"} <= matched)

        outcome = grp.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        self.assertEqual(Ticket.search_count([("id", "in", [t1.id, t2.id])]), 1)
        master = Ticket.browse(master_id)
        self.assertTrue(master.exists())
        self.assertIn("Merged duplicate entry", " ".join(master.message_ids.mapped("body")))
        self.assertFalse(grp.exists())

    def test_manual_deduplicates_action_on_tickets(self):
        Ticket = self.env["helpdesk.ticket"]
        t1 = Ticket.create({"name": "ZX-Manual ticket", "team_id": self.team.id})
        t2 = Ticket.create({"name": "ZX-Manual ticket", "team_id": self.team.id})
        action = self.env["data_merge.record"].action_deduplicates(t1 | t2)
        self.assertEqual(action["res_model"], "data_merge.record")
        rows = self.env["data_merge.record"].search(action["domain"])
        self.assertEqual(set(rows.mapped("res_id")), {t1.id, t2.id})
        rows.action_validate_merge()
        self.assertEqual(Ticket.search_count([("id", "in", [t1.id, t2.id])]), 1)
