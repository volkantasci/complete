# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDataMergeUtm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cfgs = {
            model: cls.env.ref(f"data_merge_utm.data_merge_model_{model.replace('.', '_')}")
            for model in ("utm.source", "utm.medium", "utm.campaign")
        }

    def test_auto_install_with_utm(self):
        modules = self.env["ir.module.module"].sudo()
        for name in ("data_merge", "utm", "data_merge_utm"):
            mod = modules.search([("name", "=", name)], limit=1)
            self.assertEqual(mod.state, "installed")
        expected_mode = "accent" if self.env.registry.has_unaccent else "exact"
        for model, cfg in self.cfgs.items():
            self.assertEqual(cfg.res_model_name, model)
            self.assertEqual(cfg.rule_ids.mapped("field_id.name"), ["name"])
            self.assertEqual(cfg.rule_ids.mapped("match_mode"), [expected_mode])
            self.assertEqual(cfg.similarity_threshold, 0)

    def test_utm_manual_merge_action(self):
        for model in self.cfgs:
            Model = self.env[model]
            first = Model.create({"name": "ZX-Manual Merged A"})
            second = Model.create({"name": "ZX-Manual Merged B"})
            action = self.env["data_merge.record"].action_deduplicates(first | second)
            self.assertEqual(action["res_model"], "data_merge.record")
            rows = self.env["data_merge.record"].search(action["domain"])
            self.assertEqual(set(rows.mapped("res_id")), {first.id, second.id})
            rows.action_validate_merge()
            self.assertEqual(Model.search_count([("id", "in", [first.id, second.id])]), 1)

    def _assert_accent_duplicates(self, model, vals_a, vals_b):
        if not self.env.registry.has_unaccent:
            self.skipTest("PostgreSQL unaccent extension is not installed")
        Model = self.env[model]
        first = Model.create(vals_a)
        second = Model.create(vals_b)
        cfg = self.cfgs[model]
        cfg.write({"domain": f"[('id', 'in', {[first.id, second.id]})]"})
        cfg.find_duplicates()
        grp = self.env["data_merge.group"].search([("model_id", "=", cfg.id)])
        self.assertEqual(len(grp), 1, f"{model}: one duplicate group expected")
        self.assertEqual(set(grp.record_ids.mapped("res_id")), {first.id, second.id})
        grp.merge_records()
        self.assertEqual(Model.search_count([("id", "in", [first.id, second.id])]), 1)
        self.assertFalse(grp.exists())

    def test_utm_accent_duplicates(self):
        # UTM names are unique per model (UNIQUE constraint), so only case/accent
        # variants can be duplicates; they match only with PostgreSQL unaccent.
        self._assert_accent_duplicates(
            "utm.source", {"name": "ZX-Source Café"}, {"name": "zx-source cafe"}
        )
        self._assert_accent_duplicates(
            "utm.medium", {"name": "ZX-Medium Café"}, {"name": "zx-medium cafe"}
        )
        self._assert_accent_duplicates(
            "utm.campaign", {"title": "ZX-Campaign Café"}, {"title": "zx-campaign cafe"}
        )
