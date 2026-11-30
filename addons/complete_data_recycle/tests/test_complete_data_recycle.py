# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteDataRecycle(TransactionCase):
    def test_field_normalization_and_duplicate_dedup(self):
        partner_model = self.env["ir.model"]._get("res.partner")
        name_field = self.env["ir.model.fields"].search([
            ("model_id", "=", partner_model.id),
            ("name", "=", "name"),
        ], limit=1)
        email_field = self.env["ir.model.fields"].search([
            ("model_id", "=", partner_model.id),
            ("name", "=", "email"),
        ], limit=1)

        p1 = self.env["res.partner"].create({
            "name": "  acME   inDUstries  ",
            "email": "dup.check@example.org",
            "ref": "CLEAN-TEST-1",
        })
        p2 = self.env["res.partner"].create({
            "name": "Acme Duplicate Branch",
            "email": "DUP.CHECK@example.org",
            "ref": "CLEAN-TEST-1",
        })

        # 1. Field normalization rule (Title Case)
        fmt_rule = self.env["complete.cleaning.rule"].create({
            "name": "Normalize Partner Names",
            "res_model_id": partner_model.id,
            "field_id": name_field.id,
            "domain": "[('ref', '=', 'CLEAN-TEST-1')]",
            "action_type": "title_case",
        })
        found = fmt_rule.action_scan_cleaning()
        self.assertGreaterEqual(found, 1)
        sugg = fmt_rule.suggestion_ids.filtered(lambda s: s.res_id == p1.id)
        self.assertEqual(sugg.suggested_value, "Acme Industries")
        sugg.action_apply()
        self.assertEqual(p1.name, "Acme Industries")
        self.assertEqual(sugg.state, "applied")

        # 2. Duplicate detection by normalized email
        dup_rule = self.env["complete.cleaning.rule"].create({
            "name": "Find Duplicate Emails",
            "res_model_id": partner_model.id,
            "field_id": email_field.id,
            "domain": "[('ref', '=', 'CLEAN-TEST-1')]",
            "action_type": "duplicate_check",
        })
        dup_count = dup_rule.action_scan_cleaning()
        self.assertEqual(dup_count, 1)
        dup_sugg = dup_rule.suggestion_ids[0]
        self.assertEqual(dup_sugg.res_id, p2.id)
        self.assertEqual(dup_sugg.master_res_id, p1.id)
        dup_sugg.action_apply()
        self.assertFalse(p2.active)
        self.assertTrue(p1.active)

    def test_recycle_manual_and_automatic_archive(self):
        partner_model = self.env["ir.model"]._get("res.partner")
        stale = self.env["res.partner"].create({
            "name": "Obsolete Test Contact",
            "ref": "RECYCLE-TAG-99",
        })
        rule = self.env["complete.recycle.rule"].create({
            "name": "Archive Tagged Stale Contacts",
            "res_model_id": partner_model.id,
            "domain": "[('ref', '=', 'RECYCLE-TAG-99')]",
            "recycle_mode": "manual",
            "recycle_action": "archive",
        })
        queued = rule.action_scan_records()
        self.assertEqual(queued, 1)
        self.assertEqual(rule.pending_count, 1)
        self.assertTrue(stale.active)

        rule.record_ids.action_validate()
        self.assertFalse(stale.active)
        self.assertEqual(rule.pending_count, 0)

        # Automatic mode immediately archives newly matching record
        auto_rec = self.env["res.partner"].create({
            "name": "Auto Stale Contact",
            "ref": "RECYCLE-TAG-AUTO",
        })
        auto_rule = self.env["complete.recycle.rule"].create({
            "name": "Auto Archive Contacts",
            "res_model_id": partner_model.id,
            "domain": "[('ref', '=', 'RECYCLE-TAG-AUTO')]",
            "recycle_mode": "automatic",
            "recycle_action": "archive",
        })
        auto_rule.action_scan_records()
        self.assertFalse(auto_rec.active)
