# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_ai_fields: configuration validation, generation, policy,
permissions, logging, wizard, cron, view button injection, and value parsing.

The AI gateway is always mocked (complete.ai.gateway.complete_sync); no HTTP
request and no live key are needed.
"""

from __future__ import annotations

from unittest.mock import patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged

GATEWAY_ENDPOINT = "http://ai-gateway.local:8000"


class _GatewayMixin:
    @classmethod
    def _set_gateway(cls):
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", GATEWAY_ENDPOINT)
        params.set_int("complete_ai_gateway.timeout", 30)

    def _mock_sync(self, text, calls=None):
        """Patch complete_sync and record the messages sent to the gateway."""
        captured = calls if calls is not None else []

        def fake_complete_sync(messages, **kwargs):
            captured.append({"messages": messages, "kwargs": kwargs})
            return {"text": text, "raw": {"content": text}}

        return patch.object(
            type(self.env["complete.ai.gateway"]), "complete_sync", side_effect=fake_complete_sync
        ), captured

    def _new_partner(self, name="Acme Ltd", **vals):
        return self.env["res.partner"].create({"name": name, **vals})

    def _sample_config(self, **overrides):
        vals = {
            "name": "Partner Description",
            "model_name": "res.partner",
            "field_name": "ref",
            "instructions": "Write a one-sentence partner summary.",
            "context_field_names": "name,email",
            "overwrite_mode": "fill_empty",
        }
        vals.update(overrides)
        return self.env["complete.ai.field"].create(vals)


@tagged("post_install", "-at_install")
class TestCompleteAiFields(TransactionCase, _GatewayMixin):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._set_gateway()
        cls.group_user = cls.env.ref("complete_ai_fields.group_ai_fields_user")
        cls.group_manager = cls.env.ref("complete_ai_fields.group_ai_fields_manager")

    # -- configuration validation -------------------------------------------------
    def test_01_config_validation(self):
        with self.assertRaises(ValidationError):
            self._sample_config(model_name="no.such.model")
        with self.assertRaises(ValidationError):
            self._sample_config(field_name="no_such_field")
        with self.assertRaises(ValidationError):
            self._sample_config(field_name="category_id")  # many2many is not a supported target
        with self.assertRaises(ValidationError):
            self._sample_config(field_name="image_1920")  # binary is not a supported target
        with self.assertRaises(ValidationError):
            self._sample_config(model_name="x_custom.model")
        with self.assertRaises(ValidationError):
            self._sample_config(max_context_chars=10)
        config = self._sample_config()
        self.assertEqual(config.model_label, self.env["res.partner"]._description)
        self.assertEqual(config.field_label, "Reference")
        self.assertEqual(config.target_type, "char")
        self.assertIn("name", config._resolve_context_fields())
        self.assertNotIn("ref", config._resolve_context_fields())

    def test_02_context_field_model_mismatch_rejected(self):
        other = (
            self.env["ir.model.fields"]
            .sudo()
            .search([("model", "=", "res.company"), ("name", "=", "name")], limit=1)
        )
        with self.assertRaises(ValidationError):
            self._sample_config(context_field_ids=[(6, 0, other.ids)])

    # -- generation ---------------------------------------------------------------
    def test_03_generate_fills_empty_field_from_context(self):
        config = self._sample_config()
        partner = self._new_partner(name="Acme Ltd", email="info@acme.example")
        patch_ctx, calls = self._mock_sync("  Acme Ltd is a supply partner.  \n")
        with patch_ctx:
            result = config._generate_for_record(partner)
        self.assertEqual(result["status"], "success")
        self.assertTrue(result["adopted"])
        self.assertEqual(partner.ref, "Acme Ltd is a supply partner.")
        # Gateway called once through complete_ai_gateway.complete_sync, never OpenRouter.
        self.assertEqual(len(calls), 1)
        sent = calls[0]["messages"]
        self.assertEqual(sent[0]["role"], "system")
        self.assertEqual(sent[1]["role"], "user")
        self.assertIn("Record context:", sent[1]["content"])
        self.assertIn("Acme Ltd", sent[1]["content"])
        self.assertIn("info@acme.example", sent[1]["content"])
        self.assertIn("Write a one-sentence partner summary.", sent[1]["content"])
        self.assertIn("(ref)", sent[1]["content"])
        self.assertEqual(calls[0]["kwargs"]["usage"], "ai_field")
        self.assertEqual(calls[0]["kwargs"]["res_model"], "res.partner")
        self.assertEqual(calls[0]["kwargs"]["res_id"], partner.id)
        # Audit: one successful field log row and gateway call log row.
        logs = self.env["complete.ai.field.log"].search(
            [("config_id", "=", config.id), ("res_id", "=", partner.id)]
        )
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs.status, "success")
        self.assertIn("supply partner", logs.raw_output)
        self.assertEqual(config.run_count, 1)
        self.assertEqual(config.last_status, "success")
        self.assertEqual(config.log_count, 1)

    def test_04_context_excludes_unlisted_fields(self):
        config = self._sample_config(context_field_names="name")
        partner = self._new_partner(name="Only Name GmbH", email="secret@only.example")
        _patch, calls = self._mock_sync("ok")
        with _patch:
            config._generate_for_record(partner)
        prompt = calls[0]["messages"][1]["content"]
        self.assertIn("Only Name GmbH", prompt)
        self.assertNotIn("secret@only.example", prompt)

    def test_05_fill_empty_policy_skips_existing_value(self):
        config = self._sample_config(overwrite_mode="fill_empty")
        partner = self._new_partner(ref="Existing note")
        patch_ctx, calls = self._mock_sync("Overwrite attempt")
        with patch_ctx:
            result = config._generate_for_record(partner)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(partner.ref, "Existing note")
        self.assertEqual(len(calls), 0)
        self.assertEqual(
            self.env["complete.ai.field.log"].search_count(
                [("config_id", "=", config.id), ("status", "=", "skipped")]
            ),
            1,
        )

    def test_06_confirm_policy_and_overwrite(self):
        config = self._sample_config(overwrite_mode="confirm")
        partner = self._new_partner(ref="Existing note")
        patch_ctx, calls = self._mock_sync("New summary")
        with patch_ctx:
            # Without confirmation, confirm policy returns skipped and does not call the gateway.
            result = config._generate_for_record(partner)
            self.assertEqual(result["status"], "skipped")
            self.assertEqual(len(calls), 0)
            # Confirmed: overwrite happens.
            result = config._generate_for_record(partner, confirm_overwrite=True)
        self.assertEqual(result["status"], "success")
        self.assertEqual(partner.ref, "New summary")
        # Confirm policy via action_open_generate opens a wizard for a non-empty field.
        action = config.action_open_generate(partner)
        self.assertEqual(action["res_model"], "complete.ai.field.wizard")
        wizard = self.env["complete.ai.field.wizard"].browse(action["res_id"])
        self.assertFalse(wizard.overwrite)
        wizard.write({"overwrite": True})
        patch_ctx, calls = self._mock_sync("Wizard confirmed value")
        with patch_ctx:
            wizard.action_generate()
        self.assertEqual(partner.ref, "Wizard confirmed value")
        self.assertEqual(len(calls), 1)

    def test_07_overwrite_policy_always_overwrites(self):
        config = self._sample_config(overwrite_mode="overwrite")
        partner = self._new_partner(ref="Old")
        patch_ctx, calls = self._mock_sync("Always new")
        with patch_ctx:
            result = config._generate_for_record(partner)
        self.assertEqual(result["status"], "success")
        self.assertEqual(partner.ref, "Always new")
        self.assertEqual(len(calls), 1)

    # -- gateway errors / parsing --------------------------------------------------
    def test_08_gateway_error_logged_and_not_raising(self):
        config = self._sample_config()
        partner = self._new_partner(ref="")
        with patch.object(
            type(self.env["complete.ai.gateway"]),
            "complete_sync",
            side_effect=UserError("AI Gateway returned HTTP 502: bad gateway"),
        ):
            result = config._generate_for_record(partner)
        self.assertEqual(result["status"], "error")
        self.assertIn("502", result["message"])
        self.assertEqual(partner.ref, "")
        self.assertEqual(config.last_status, "error")
        log = self.env["complete.ai.field.log"].search([("config_id", "=", config.id)], limit=1)
        self.assertEqual(log.status, "error")
        self.assertIn("502", log.error_message)

    def test_09_unparseable_answer_is_error(self):
        config = self._sample_config(field_name="parent_id", context_field_names="name")
        # country_id is a many2one; an answer that matches no record must not store anything.
        partner = self._new_partner()
        partner.write({"country_id": False, "parent_id": False})
        patch_ctx, _calls = self._mock_sync("this does not match any country code xyzzy")
        with patch_ctx:
            result = config._generate_for_record(partner)
        self.assertEqual(result["status"], "error")
        self.assertFalse(partner.parent_id)
        self.assertIn("No res.partner record", result["message"])

    def test_10_value_parsing_types(self):
        partner = self._new_partner()
        from odoo.addons.complete_ai_fields.models.ai_field_api import parse_value

        self.assertEqual(
            parse_value(partner, "comment", "```text\nHello world\n```"), "Hello world"
        )
        self.assertEqual(parse_value(partner, "function", "CFO"), "CFO")
        self.assertEqual(parse_value(partner, "active", "yes"), True)
        self.assertEqual(parse_value(partner, "active", "no"), False)
        with self.assertRaises(ValueError):
            parse_value(partner, "active", "maybe")

        # integer / float / date parsing on a small in-memory record proxy
        class _Field:
            def __init__(self, ttype, selection=None):
                self.type = ttype
                self.selection = selection or []
                self.comodel_name = "res.partner"

        class _FakeRecord:
            _fields = {
                "qty": _Field("integer"),
                "price": _Field("float"),
                "when": _Field("date"),
                "moment": _Field("datetime"),
                "state": _Field("selection", [("draft", "Draft"), ("done", "Done")]),
                "partner_id": _Field("many2one"),
            }
            env = partner.env

        fake = _FakeRecord()
        self.assertEqual(parse_value(fake, "qty", "42 units"), 42)
        self.assertEqual(parse_value(fake, "price", "12,50 TL"), 12.5)
        self.assertEqual(parse_value(fake, "price", "1,234.50"), 1234.5)
        self.assertEqual(parse_value(fake, "when", "Due 2027-03-04"), "2027-03-04")
        self.assertEqual(parse_value(fake, "moment", "2027-03-04T10:20:00Z"), "2027-03-04 10:20:00")
        self.assertEqual(parse_value(fake, "state", "Done"), "done")
        self.assertEqual(parse_value(fake, "state", "draft"), "draft")
        with self.assertRaises(ValueError):
            parse_value(fake, "state", "unknown")
        self.assertEqual(parse_value(fake, "partner_id", partner.name), partner.id)
        with self.assertRaises(ValueError):
            parse_value(fake, "partner_id", str(partner.id + 999999))

    # -- permissions ----------------------------------------------------------------
    def test_11_permission_group_required(self):
        config = self._sample_config()
        partner = self._new_partner()
        user = self.env["res.users"].create(
            {
                "name": "AI Reader",
                "login": "ai_reader_test",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        patch_ctx, _calls = self._mock_sync("ok")
        with patch_ctx:
            with self.assertRaises(AccessError):
                config.with_user(user)._generate_for_record(partner)
            # Add the AI fields user group: generation works.
            user.write({"group_ids": [(4, self.group_user.id)]})
            result = config.with_user(user)._generate_for_record(partner)
        self.assertEqual(result["status"], "success")
        self.assertEqual(partner.ref, "ok")

    def test_12_require_permission_off_allows_writers(self):
        config = self._sample_config(require_permission=False)
        partner = self._new_partner()
        user = self.env["res.users"].create(
            {
                "name": "Plain Writer",
                "login": "plain_writer_test",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        patch_ctx, _calls = self._mock_sync("allowed")
        with patch_ctx:
            result = config.with_user(user)._generate_for_record(partner)
        self.assertEqual(result["status"], "success")
        self.assertEqual(partner.ref, "allowed")

    # -- recordsets/wizard/cron -----------------------------------------------------
    def test_13_generate_for_records(self):
        config = self._sample_config()
        partners = (
            self._new_partner("One")
            | self._new_partner("Two")
            | self._new_partner("Three", ref="Has value")
        )
        patch_ctx, calls = self._mock_sync("Generated summary")
        with patch_ctx:
            summary = config._generate_for_records(partners)
        self.assertEqual(summary["processed"], 3)
        self.assertEqual(summary["updated"], 2)
        self.assertEqual(summary["skipped"], 1)
        self.assertEqual(summary["errors"], [])
        self.assertEqual(partners[0].ref, "Generated summary")
        self.assertEqual(partners[1].ref, "Generated summary")
        self.assertEqual(partners[2].ref, "Has value")
        self.assertEqual(len(calls), 2)

    def test_14_wizard_generates_for_selection(self):
        config = self._sample_config()
        partners = self._new_partner("W1") | self._new_partner("W2")
        wizard = self.env["complete.ai.field.wizard"].create(
            {
                "config_id": config.id,
                "res_model": "res.partner",
                "record_ids_text": ",".join(str(partner.id) for partner in partners),
                "overwrite": False,
            }
        )
        patch_ctx, calls = self._mock_sync("Wizard value")
        with patch_ctx:
            action = wizard.action_generate()
        self.assertEqual(action["res_model"], "complete.ai.field.wizard")
        self.assertIn("updated: 2", wizard.result_message)
        self.assertEqual(wizard.state, "done")
        self.assertEqual(partners[0].ref, "Wizard value")
        self.assertEqual(partners[1].ref, "Wizard value")
        self.assertEqual(len(calls), 2)

    def test_15_cron_fills_empty_fields_only_for_opted_in_configs(self):
        config = self._sample_config(overwrite_mode="fill_empty", cron_enabled=True)
        plain = self._sample_config(name="No cron", cron_enabled=False, field_name="ref")
        partner = self._new_partner("Cron Target")
        patch_ctx, calls = self._mock_sync("Cron summary")
        with patch_ctx:
            updated = self.env["complete.ai.field"]._cron_generate_empty_fields()
        self.assertGreaterEqual(updated, 1)
        self.assertEqual(partner.ref, "Cron summary")
        self.assertGreaterEqual(len(calls), 1)
        runs = self.env["complete.ai.field.run"].search([("config_id", "=", config.id)])
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs.run_type, "scheduled")
        self.assertEqual(runs.updated_count, updated)
        self.assertEqual(runs.processed_count, updated)
        self.assertFalse(plain.cron_enabled)

    # -- view button injection ------------------------------------------------------
    def test_16_form_view_button_injection(self):
        config = self._sample_config(name="Partner AI Summary")
        partner_view = self.env["res.partner"].get_view(view_type="form")
        arch = partner_view["arch"]
        self.assertIn("data-ai-field-id", arch)
        self.assertIn("action_complete_ai_generate", arch)
        self.assertIn("Partner AI Summary", arch)
        # The button is in the header (or sheet) of the injected arch.
        self.assertIn(f'data-ai-field-id="{config.id}"', arch)
        # Inactive configs inject nothing.
        config.write({"active": False})
        arch_after = self.env["res.partner"].get_view(view_type="form")["arch"]
        self.assertNotIn(f'data-ai-field-id="{config.id}"', arch_after)

    def test_17_action_generate_now_and_open_generate(self):
        config = self._sample_config(overwrite_mode="confirm")
        partner = self._new_partner()
        patch_ctx, calls = self._mock_sync("Action value")
        with patch_ctx:
            action = config.with_context(
                default_res_model="res.partner", default_res_id=partner.id
            ).action_open_generate()
        self.assertEqual(action["res_model"], "res.partner")
        self.assertEqual(partner.ref, "Action value")
        self.assertEqual(len(calls), 1)
        # generate_now always confirms overwrite.
        patch_ctx, calls = self._mock_sync("Second value")
        with patch_ctx:
            action = config.with_context(
                default_res_model="res.partner", default_res_id=partner.id
            ).action_generate_now()
        self.assertEqual(partner.ref, "Second value")
        self.assertEqual(action["res_id"], partner.id)
