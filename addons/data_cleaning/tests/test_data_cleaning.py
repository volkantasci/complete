# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import psycopg2
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestDataCleaningSuite(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Cleaning Branch B"})
        cls.im_partner = cls.env["ir.model"]._get("res.partner")
        cls.im_cat = cls.env["ir.model"]._get("res.partner.category")
        cls.im_industry = cls.env["ir.model"]._get("res.partner.industry")

    def _field(self, model_name, fname):
        return self.env["ir.model.fields"]._get(model_name, fname)

    def test_a01_exact_match_master_election_and_idempotence(self):
        cat_a = self.env["res.partner.category"].create({"name": "ZXQ-Exact-Tag"})
        cat_b = self.env["res.partner.category"].create({"name": "ZXQ-Exact-Tag"})
        cat_c = self.env["res.partner.category"].create({"name": "ZXQ-Unique-Tag"})
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Exact Tags",
                "res_model_id": self.im_cat.id,
                "domain": "[('name', 'ilike', 'ZXQ-')]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.category", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        cfg.find_duplicates()
        groups = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        self.assertEqual(len(groups), 1)
        self.assertEqual(set(groups.record_ids.mapped("res_id")), {cat_a.id, cat_b.id})
        self.assertNotIn(cat_c.id, groups.record_ids.mapped("res_id"))
        master = groups.record_ids.filtered("is_master")
        self.assertEqual(master.res_id, cat_a.id)
        self.assertEqual(groups.similarity, 1.0)

        # Idempotent rescan
        cfg.find_duplicates()
        self.assertEqual(self.env["data_merge.group"].search_count([("model_id", "=", cfg.id)]), 1)

    def test_a02_accent_case_insensitive_clustering(self):
        if not self.env.registry.has_unaccent:
            self.skipTest("PostgreSQL unaccent extension is not installed")
        i1 = self.env["res.partner.industry"].create({"name": "Café Nord"})
        i2 = self.env["res.partner.industry"].create({"name": "cafe nord"})
        i3 = self.env["res.partner.industry"].create({"name": "CAFÉ NORD"})
        i4 = self.env["res.partner.industry"].create({"name": "Harbor Trust"})
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Accent Industries",
                "res_model_id": self.im_industry.id,
                "domain": f"[('id', 'in', {[i1.id, i2.id, i3.id, i4.id]})]",
                "similarity_threshold": 0,
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.industry", "name").id,
                            "match_mode": "accent",
                        }
                    )
                ],
            }
        )
        cfg.find_duplicates()
        groups = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        self.assertEqual(len(groups), 1)
        self.assertEqual(set(groups.record_ids.mapped("res_id")), {i1.id, i2.id, i3.id})

    def test_a03_transitive_clustering_across_rules(self):
        p1 = self.env["res.partner"].create(
            {"name": "TRN-Cluster Alpha", "email": "alpha1@example.test", "is_company": False}
        )
        p2 = self.env["res.partner"].create(
            {"name": "TRN-Cluster Alpha", "email": "shared@example.test", "is_company": False}
        )
        p3 = self.env["res.partner"].create(
            {"name": "TRN-Cluster Beta", "email": "shared@example.test", "is_company": False}
        )
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Transitive Contacts",
                "res_model_id": self.im_partner.id,
                "domain": f"[('id', 'in', {[p1.id, p2.id, p3.id]})]",
                "similarity_threshold": 0,
                "rule_ids": [
                    Command.create(
                        {"field_id": self._field("res.partner", "name").id, "match_mode": "exact"}
                    ),
                    Command.create(
                        {"field_id": self._field("res.partner", "email").id, "match_mode": "exact"}
                    ),
                ],
            }
        )
        cfg.find_duplicates()
        groups = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        self.assertEqual(len(groups), 1)
        self.assertEqual(set(groups.record_ids.mapped("res_id")), {p1.id, p2.id, p3.id})

    def test_a04_cross_company_scoping(self):
        p_a = self.env["res.partner"].create(
            {"name": "XCOMP-Mirror", "company_id": self.company_a.id}
        )
        p_b = self.env["res.partner"].create(
            {"name": "XCOMP-Mirror", "company_id": self.company_b.id}
        )
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Cross Company",
                "res_model_id": self.im_partner.id,
                "domain": f"[('id', 'in', {[p_a.id, p_b.id]})]",
                "mix_by_company": False,
                "rule_ids": [
                    Command.create(
                        {"field_id": self._field("res.partner", "name").id, "match_mode": "exact"}
                    )
                ],
            }
        )
        cfg.find_duplicates()
        self.assertEqual(self.env["data_merge.group"].search_count([("model_id", "=", cfg.id)]), 0)

        cfg.write({"mix_by_company": True})
        cfg.find_duplicates()
        self.assertEqual(self.env["data_merge.group"].search_count([("model_id", "=", cfg.id)]), 1)

    def test_a05_similarity_threshold_pruning(self):
        i1 = self.env["res.partner.industry"].create(
            {"name": "SIM-Sector", "full_name": "Maritime Oslo"}
        )
        i2 = self.env["res.partner.industry"].create(
            {"name": "SIM-Sector", "full_name": "Aviation Bergen"}
        )
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Threshold Industries",
                "res_model_id": self.im_industry.id,
                "domain": f"[('id', 'in', {[i1.id, i2.id]})]",
                "similarity_threshold": 10,
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.industry", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        self.assertEqual(len(grp), 1)
        sim_pct = int(grp.similarity * 100)
        self.assertLess(sim_pct, 100)

        cfg.write({"similarity_threshold": min(100, sim_pct + 5)})
        self.assertFalse(grp.exists())

        cfg.write({"similarity_threshold": 10})
        self.assertEqual(self.env["data_merge.group"].search_count([("model_id", "=", cfg.id)]), 0)
        cfg.find_duplicates()
        self.assertEqual(self.env["data_merge.group"].search_count([("model_id", "=", cfg.id)]), 1)

    def test_a06_generic_merge_archive_transfers_links_and_logs(self):
        master = self.env["res.partner.industry"].create(
            {"name": "GEN-Credit Union", "full_name": "Vienna Cooperative"}
        )
        source = self.env["res.partner.industry"].create(
            {"name": "GEN-Credit Union", "full_name": "Graz Cooperative"}
        )
        holder = self.env["res.partner"].create(
            {"name": "Account Holder", "industry_id": source.id}
        )
        attachment = self.env["ir.attachment"].create(
            {
                "name": "kyc.txt",
                "res_model": "res.partner.industry",
                "res_id": source.id,
                "raw": b"verified",
            }
        )
        follower_partner = self.env["res.partner"].create({"name": "Sector Watcher"})
        self.env["mail.followers"].create(
            {
                "res_model": "res.partner.industry",
                "res_id": source.id,
                "partner_id": follower_partner.id,
            }
        )
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Generic Archive",
                "res_model_id": self.im_industry.id,
                "removal_mode": "archive",
                "domain": f"[('id', 'in', {[master.id, source.id]})]",
                "similarity_threshold": 0,
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.industry", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        src_row = grp.record_ids.filtered(lambda r: r.res_id == source.id)
        preview = grp.get_merge_preview(src_row.id)
        self.assertEqual(preview["master_id"], master.id)
        self.assertEqual(preview["source_id"], source.id)
        self.assertTrue(
            any(
                r["field"] == "name" and r["matched"] for r in preview["deduplication_rule_mapping"]
            )
        )

        outcome = grp.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        self.assertEqual(holder.industry_id, master)
        self.assertEqual(attachment.res_id, master.id)
        self.assertTrue(
            self.env["mail.followers"].search_count(
                [
                    ("res_model", "=", "res.partner.industry"),
                    ("res_id", "=", master.id),
                    ("partner_id", "=", follower_partner.id),
                ]
            )
        )
        self.assertFalse(source.active)
        self.assertFalse(grp.exists())

    def test_a07_generic_merge_delete_and_m2m_dedup(self):
        ind_a = self.env["res.partner.industry"].create(
            {"name": "DEL-Logistics", "full_name": "Logistics"}
        )
        ind_b = self.env["res.partner.industry"].create(
            {"name": "DEL-Logistics", "full_name": "Logistics"}
        )
        p = self.env["res.partner"].create({"name": "Freight Corp", "industry_id": ind_b.id})
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Generic Delete",
                "res_model_id": self.im_industry.id,
                "removal_mode": "delete",
                "domain": f"[('id', 'in', {[ind_a.id, ind_b.id]})]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.industry", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        grp.merge_records()
        self.assertEqual(p.industry_id, ind_a)
        self.assertFalse(ind_b.exists())

        # Verify M2M join deduplication when both tags share the same partner
        t1 = self.env["res.partner.category"].create({"name": "M2M-VIP"})
        t2 = self.env["res.partner.category"].create({"name": "M2M-VIP"})
        p.write({"category_id": [Command.set([t1.id, t2.id])]})
        t_cfg = self.env["data_merge.model"].create(
            {
                "name": "Test M2M Delete",
                "res_model_id": self.im_cat.id,
                "removal_mode": "delete",
                "domain": f"[('id', 'in', {[t1.id, t2.id]})]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.category", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        t_cfg.find_duplicates()
        t_grp = self.env["data_merge.group"].search([("model_id", "=", t_cfg.id)])
        t_grp.merge_records()
        self.assertEqual(p.category_id, t1)
        self.assertFalse(t2.exists())

    def test_a08_partner_specialized_merge_and_hash_guard(self):
        p_main = self.env["res.partner"].create(
            {"name": "PRT-Nadia Novak", "email": "nadia@example.test"}
        )
        p_dup = self.env["res.partner"].create(
            {"name": "PRT-Nadia Novak", "phone": "+1 415 555 0100"}
        )
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Partner Merge",
                "res_model_id": self.im_partner.id,
                "domain": f"[('id', 'in', {[p_main.id, p_dup.id]})]",
                "similarity_threshold": 0,
                "rule_ids": [
                    Command.create(
                        {"field_id": self._field("res.partner", "name").id, "match_mode": "exact"}
                    )
                ],
            }
        )
        self.assertTrue(cfg.custom_merge_method)
        cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        dup_row = grp.record_ids.filtered(lambda r: r.res_id == p_dup.id)
        preview = grp.get_merge_preview(dup_row.id)
        self.assertEqual(preview["master_id"], p_main.id)
        self.assertEqual(preview["source_id"], p_dup.id)

        # Guard blocks hashed accounting journal entries when present
        if "account.move" in self.env and "inalterable_hash" in self.env["account.move"]._fields:
            orig_fn = type(self.env["res.partner"])._has_hashed_journal_items
            try:
                type(self.env["res.partner"])._has_hashed_journal_items = classmethod(
                    lambda cls, partners: True
                )
                with self.assertRaises(UserError):
                    grp.merge_records()
            finally:
                type(self.env["res.partner"])._has_hashed_journal_items = orig_fn

        grp.merge_records()
        self.assertFalse(p_dup.exists())
        self.assertTrue(p_main.exists())
        self.assertTrue(p_main.message_ids)

    def test_a09_discard_and_undiscard_across_rescans(self):
        c1 = self.env["res.partner.category"].create({"name": "DSC-Label"})
        c2 = self.env["res.partner.category"].create({"name": "DSC-Label"})
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Discard Tags",
                "res_model_id": self.im_cat.id,
                "domain": f"[('id', 'in', {[c1.id, c2.id]})]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.category", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        non_master = grp.record_ids.filtered(lambda r: not r.is_master)
        grp.discard_records(non_master)
        cfg.find_duplicates()
        self.assertEqual(
            self.env["data_merge.group"]
            .with_context(active_test=False)
            .search_count([("model_id", "=", cfg.id)]),
            1,
        )
        self.assertTrue(non_master.is_discarded)
        grp.undiscard_records(non_master)
        self.assertFalse(non_master.is_discarded)
        self.assertTrue(grp.active)

    def test_a10_automatic_merge_cron_and_cleanup(self):
        i1 = self.env["res.partner.industry"].create({"name": "AUT-Solar"})
        i2 = self.env["res.partner.industry"].create({"name": "AUT-Solar"})
        cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Auto Industry",
                "res_model_id": self.im_industry.id,
                "merge_mode": "automatic",
                "removal_mode": "delete",
                "similarity_threshold": 75,
                "domain": f"[('id', 'in', {[i1.id, i2.id]})]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.industry", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        self.env["data_merge.model"]._cron_find_duplicates()
        self.assertFalse(i2.exists())
        self.assertEqual(self.env["data_merge.group"].search_count([("model_id", "=", cfg.id)]), 0)

        # Cleanup removes singleton groups when one target record disappears
        i3 = self.env["res.partner.industry"].create({"name": "CLN-Wind"})
        i4 = self.env["res.partner.industry"].create({"name": "CLN-Wind"})
        manual_cfg = self.env["data_merge.model"].create(
            {
                "name": "Test Cleanup Industry",
                "res_model_id": self.im_industry.id,
                "domain": f"[('id', 'in', {[i3.id, i4.id]})]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.industry", "name").id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        manual_cfg.find_duplicates()
        i4.unlink()
        self.env["data_merge.group"]._cron_cleanup(auto_commit=False)
        self.assertEqual(
            self.env["data_merge.group"].search_count([("model_id", "=", manual_cfg.id)]), 0
        )

    def test_a11_contextual_manual_merge_and_constraints(self):
        self.assertTrue(self.im_cat.is_merge_enabled)
        self.assertTrue(self.im_partner.hide_merge_action)
        t1 = self.env["res.partner.category"].create({"name": "CTX-One"})
        t2 = self.env["res.partner.category"].create({"name": "CTX-Two"})
        with self.assertRaises(UserError):
            self.env["data_merge.record"].action_deduplicates(t1)
        act = self.env["data_merge.record"].action_deduplicates(t1 | t2)
        self.assertEqual(act["res_model"], "data_merge.record")
        rows = self.env["data_merge.record"].search(act["domain"])
        self.assertEqual(len(rows), 2)
        outcome = rows.group_id.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        self.assertTrue(outcome["back_to_model"])

        # SQL constraint check (mute_logger outside savepoint)
        with mute_logger("odoo.sql_db"):
            with self.assertRaises(psycopg2.IntegrityError):
                with self.cr.savepoint():
                    self.env["data_merge.model"].create(
                        {
                            "name": "Invalid Freq Rule",
                            "res_model_id": self.im_cat.id,
                            "notify_frequency": 0,
                        }
                    )

    def test_a12_field_cleaning_manual_validate_and_discard(self):
        us = self.env.ref("base.us")
        partner = self.env["res.partner"].create(
            {
                "name": "  alice   mercer  ",
                "email": " alice @example.test ",
                "phone": "6502530000",
                "country_id": us.id,
                "street": "  elm street  ",
                "comment": "<p>Hello <b>World</b></p>",
            }
        )
        dc = self.env.ref("data_cleaning.data_cleaning_model_res_partner")
        dc._clean_records()
        rows = self.env["data_cleaning.record"].search(
            [("cleaning_model_id", "=", dc.id), ("res_id", "=", partner.id)]
        )
        by_field = {r.field_name: r for r in rows}
        self.assertIn("\u00a0", by_field["name"].current_value)
        self.assertEqual(by_field["name"].suggested_value, "alice mercer")
        self.assertEqual(by_field["email"].suggested_value, "alice@example.test")
        self.assertIn("+1", by_field["phone"].suggested_value)

        by_field["name"].action_validate()
        self.assertEqual(partner.name, "alice mercer")
        by_field["email"].action_discard()
        dc._clean_records()
        self.assertEqual(
            self.env["data_cleaning.record"].search_count(
                [
                    ("cleaning_model_id", "=", dc.id),
                    ("res_id", "=", partner.id),
                    ("field_name", "=", "email"),
                ]
            ),
            0,
        )

        # Case + HTML scraping
        dc2 = self.env["data_cleaning.model"].create(
            {
                "name": "Test Case & HTML",
                "res_model_id": self.im_partner.id,
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner", "street").id,
                            "action": "trim",
                            "action_trim": "superfluous",
                            "sequence": 1,
                        }
                    ),
                    Command.create(
                        {
                            "field_id": self._field("res.partner", "street").id,
                            "action": "case",
                            "action_case": "first",
                            "sequence": 2,
                        }
                    ),
                    Command.create(
                        {
                            "field_id": self._field("res.partner", "comment").id,
                            "action": "html",
                            "sequence": 3,
                        }
                    ),
                ],
            }
        )
        dc2._clean_records()
        r_map = {
            r.field_name: r
            for r in self.env["data_cleaning.record"].search(
                [("cleaning_model_id", "=", dc2.id), ("res_id", "=", partner.id)]
            )
        }
        self.assertEqual(r_map["street"].suggested_value, "Elm Street")
        self.assertEqual(r_map["comment"].suggested_value, "Hello World")

    def test_a13_automatic_cleaning_and_rule_deactivation(self):
        tag = self.env["res.partner.category"].create({"name": "  upper   tag  "})
        dc = self.env["data_cleaning.model"].create(
            {
                "name": "Auto Clean Tags",
                "res_model_id": self.im_cat.id,
                "cleaning_mode": "automatic",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": self._field("res.partner.category", "name").id,
                            "action": "trim",
                            "action_trim": "superfluous",
                            "sequence": 1,
                        }
                    ),
                    Command.create(
                        {
                            "field_id": self._field("res.partner.category", "name").id,
                            "action": "case",
                            "action_case": "upper",
                            "sequence": 2,
                        }
                    ),
                ],
            }
        )
        self.env["data_cleaning.model"]._cron_clean_records()
        self.assertEqual(tag.name, "UPPER TAG")
        self.assertEqual(
            self.env["data_cleaning.record"].search_count([("cleaning_model_id", "=", dc.id)]), 0
        )

        # Deactivating a manual rule clears queued records
        tag2 = self.env["res.partner.category"].create({"name": "lower tag"})
        dc.write({"cleaning_mode": "manual"})
        dc._clean_records()
        self.assertTrue(
            self.env["data_cleaning.record"].search_count(
                [("cleaning_model_id", "=", dc.id), ("res_id", "=", tag2.id)]
            )
        )
        dc.write({"active": False})
        self.assertEqual(
            self.env["data_cleaning.record"]
            .with_context(active_test=False)
            .search_count([("cleaning_model_id", "=", dc.id)]),
            0,
        )

    def test_a14_multicompany_isolation_and_non_admin_denied(self):
        p_a = self.env["res.partner"].create(
            {"name": "  MC-Dirty A  ", "company_id": self.company_a.id}
        )
        p_b = self.env["res.partner"].create(
            {"name": "  MC-Dirty B  ", "company_id": self.company_b.id}
        )
        dc = self.env.ref("data_cleaning.data_cleaning_model_res_partner")
        dc._clean_records()

        sys_admin = self.env["res.users"].create(
            {
                "name": "Settings Admin MC",
                "login": "dc_sys_admin_mc_test",
                "company_id": self.company_a.id,
                "company_ids": [Command.set([self.company_a.id, self.company_b.id])],
                "group_ids": [
                    Command.set(
                        [self.env.ref("base.group_user").id, self.env.ref("base.group_system").id]
                    )
                ],
            }
        )
        admin_env = self.env(user=sys_admin, context={"allowed_company_ids": [self.company_a.id]})
        vis_dc = admin_env["data_cleaning.record"].search([("res_id", "in", [p_a.id, p_b.id])])
        self.assertEqual(vis_dc.mapped("res_id"), [p_a.id])

        d_b1 = self.env["res.partner"].create({"name": "MC-Dup-B", "company_id": self.company_b.id})
        d_b2 = self.env["res.partner"].create({"name": "MC-Dup-B", "company_id": self.company_b.id})
        d_a1 = self.env["res.partner"].create({"name": "MC-Dup-A", "company_id": self.company_a.id})
        d_a2 = self.env["res.partner"].create({"name": "MC-Dup-A", "company_id": self.company_a.id})
        dm = self.env["data_merge.model"].create(
            {
                "name": "Test MC Merge Visibility",
                "res_model_id": self.im_partner.id,
                "domain": f"[('id', 'in', {[d_a1.id, d_a2.id, d_b1.id, d_b2.id]})]",
                "rule_ids": [
                    Command.create(
                        {"field_id": self._field("res.partner", "name").id, "match_mode": "exact"}
                    )
                ],
            }
        )
        dm.find_duplicates()
        vis_dm = admin_env["data_merge.record"].search([("model_id", "=", dm.id)])
        self.assertEqual(set(vis_dm.mapped("res_id")), {d_a1.id, d_a2.id})

        normal_user = self.env["res.users"].create(
            {
                "name": "Regular Employee",
                "login": "dc_regular_user_test",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        with self.assertRaises(AccessError):
            self.env["data_merge.model"].with_user(normal_user).search([])
        with self.assertRaises(AccessError):
            self.env["data_cleaning.record"].with_user(normal_user).search([])

    def test_a20_coinstall_single_app_icon_and_canonical_worksheet_fields(self):
        root_menus = self.env["ir.ui.menu"].search(
            [("parent_id", "=", False), ("name", "=", "Data Cleaning"), ("active", "=", True)]
        )
        self.assertEqual(len(root_menus), 1)
        self.assertEqual(root_menus, self.env.ref("data_recycle.menu_data_cleaning_root"))
        if (
            "quality.check" in self.env
            and "worksheet_template_id" in self.env["quality.check"]._fields
        ):
            if (
                self.env["ir.module.module"]
                .sudo()
                .search_count(
                    [("name", "=", "quality_control_worksheet"), ("state", "=", "installed")]
                )
            ):
                self.assertEqual(
                    self.env["quality.check"]._fields["worksheet_template_id"].comodel_name,
                    "worksheet.template",
                )
        if (
            "maintenance.request" in self.env
            and "worksheet_template_id" in self.env["maintenance.request"]._fields
        ):
            if (
                self.env["ir.module.module"]
                .sudo()
                .search_count([("name", "=", "maintenance_worksheet"), ("state", "=", "installed")])
            ):
                self.assertEqual(
                    self.env["maintenance.request"]._fields["worksheet_template_id"].comodel_name,
                    "worksheet.template",
                )
    def test_a14_many2one_rule_without_usable_display_name(self):
        """A14: M2O dedup falls back to related identity with no display name."""
        Partner = self.env["res.partner"]
        IndustryClass = type(self.env["res.partner.industry"])
        orig_industry_rec_name = IndustryClass._rec_name
        ind_a = self.env["res.partner.industry"].create({"name": "DN-Industry"})
        ind_b = self.env["res.partner.industry"].create({"name": "DN-Other"})
        p1 = Partner.create({"name": "DN-Alpha", "industry_id": ind_a.id})
        p2 = Partner.create({"name": "DN-Beta", "industry_id": ind_a.id})
        p3 = Partner.create({"name": "DN-Gamma", "industry_id": ind_b.id})
        p4 = Partner.create({"name": "DN-Empty"})
        try:
            # A related model whose display-name field is not a stored SQL column.
            IndustryClass._rec_name = "display_name"
            cfg = self.env["data_merge.model"].create(
                {
                    "name": "Test M2O Non-Stored Display Name",
                    "res_model_id": self.im_partner.id,
                    "domain": f"[('id', 'in', {[p1.id, p2.id, p3.id, p4.id]})]",
                    "similarity_threshold": 0,
                    "rule_ids": [
                        Command.create(
                            {
                                "field_id": self._field("res.partner", "industry_id").id,
                                "match_mode": "exact",
                            }
                        )
                    ],
                }
            )
            cfg.find_duplicates()
            groups = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
            self.assertEqual(len(groups), 1)
            self.assertEqual(set(groups.record_ids.mapped("res_id")), {p1.id, p2.id})
            self.assertNotIn(p3.id, groups.record_ids.mapped("res_id"))
            self.assertNotIn(p4.id, groups.record_ids.mapped("res_id"))

            # A related model with no display-name field at all.
            IndustryClass._rec_name = None
            cfg2 = self.env["data_merge.model"].create(
                {
                    "name": "Test M2O Missing Display Name",
                    "res_model_id": self.im_partner.id,
                    "domain": f"[('id', 'in', {[p1.id, p2.id, p3.id, p4.id]})]",
                    "similarity_threshold": 0,
                    "rule_ids": [
                        Command.create(
                            {
                                "field_id": self._field("res.partner", "industry_id").id,
                                "match_mode": "exact",
                            }
                        )
                    ],
                }
            )
            cfg2.find_duplicates()
            groups2 = self.env["data_merge.group"].search([("model_id", "=", cfg2.id)])
            self.assertEqual(len(groups2), 1)
            self.assertEqual(set(groups2.record_ids.mapped("res_id")), {p1.id, p2.id})

            # A stored display-name column keeps matching by display name.
            IndustryClass._rec_name = orig_industry_rec_name
            ind_c1 = self.env["res.partner.industry"].create({"name": "DN-Same Label"})
            ind_c2 = self.env["res.partner.industry"].create({"name": "DN-Same Label"})
            q1 = Partner.create({"name": "DN-Q1", "industry_id": ind_c1.id})
            q2 = Partner.create({"name": "DN-Q2", "industry_id": ind_c2.id})
            cfg3 = self.env["data_merge.model"].create(
                {
                    "name": "Test M2O Stored Display Name",
                    "res_model_id": self.im_partner.id,
                    "domain": f"[('id', 'in', {[q1.id, q2.id]})]",
                    "similarity_threshold": 0,
                    "rule_ids": [
                        Command.create(
                            {
                                "field_id": self._field("res.partner", "industry_id").id,
                                "match_mode": "exact",
                            }
                        )
                    ],
                }
            )
            cfg3.find_duplicates()
            groups3 = self.env["data_merge.group"].search([("model_id", "=", cfg3.id)])
            self.assertEqual(len(groups3), 1)
            self.assertEqual(set(groups3.record_ids.mapped("res_id")), {q1.id, q2.id})
        finally:
            IndustryClass._rec_name = orig_industry_rec_name

    def test_a15_merge_recomputes_stored_computed_master_field(self):
        """A15: stored computed master totals reflect re-pointed one2many rows."""
        if "purchase.order" not in self.env:
            self.skipTest(
                "purchase.order provides a stored computed one2many total; "
                "it is available through the approvals_purchase module."
            )
        vendor = self.env["res.partner"].create({"name": "Merge Vendor A15"})
        product = self.env["product.product"].create({
            "name": "Merge Widget A15",
            "purchase_ok": True,
        })
        po_master = self.env["purchase.order"].create({
            "partner_id": vendor.id,
            "company_id": self.company_a.id,
        })
        po_source = self.env["purchase.order"].create({
            "partner_id": vendor.id,
            "company_id": self.company_a.id,
        })
        line_master = self.env["purchase.order.line"].create({
            "order_id": po_master.id,
            "product_id": product.id,
            "product_qty": 1.0,
            "price_unit": 100.0,
        })
        line_source = self.env["purchase.order.line"].create({
            "order_id": po_source.id,
            "product_id": product.id,
            "product_qty": 2.0,
            "price_unit": 100.0,
        })
        self.assertEqual(po_master.amount_untaxed, 100.0)
        self.assertEqual(po_source.amount_untaxed, 200.0)
        po_source.button_cancel()
        self.env.flush_all()
        po_master.invalidate_recordset()
        self.assertEqual(po_master.amount_untaxed, 100.0)
        cfg = self.env["data_merge.model"].create({
            "name": "Test Generic Recompute A15",
            "res_model_id": self.env["ir.model"]._get("purchase.order").id,
            "removal_mode": "delete",
        })
        grp = self.env["data_merge.group"].create({"model_id": cfg.id})
        self.env["data_merge.record"].create([
            {"group_id": grp.id, "res_id": po_master.id, "is_master": True},
            {"group_id": grp.id, "res_id": po_source.id},
        ])
        outcome = grp.merge_records()
        self.assertEqual(outcome["records_merged"], 1)
        self.assertFalse(po_source.exists())
        self.assertEqual(line_master.order_id, po_master)
        self.assertEqual(line_source.order_id, po_master)
        self.assertEqual(len(po_master.order_line), 2)
        # The stored computed total includes the re-pointed source line at once.
        self.assertEqual(po_master.amount_untaxed, 300.0)
        self.env.flush_all()
        po_master.invalidate_recordset()
        self.assertEqual(po_master.amount_untaxed, 300.0)
        self.env.cr.execute(
            "SELECT amount_untaxed FROM purchase_order WHERE id = %s", (po_master.id,)
        )
        self.assertEqual(self.env.cr.fetchone()[0], 300.0)
