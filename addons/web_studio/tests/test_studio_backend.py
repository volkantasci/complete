# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import zipfile

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebStudioBackend(TransactionCase):
    """Verify Studio tracking, 14-feature scaffolding, view diff/safety, approvals, and export."""

    def test_studio_tracking_noupdate_and_virtual_module(self):
        # Creating a record in studio context assigns a studio_customization XML ID
        new_group = (
            self.env["res.groups"]
            .with_context(studio=True)
            .create({"name": "Studio Tracked Group"})
        )
        imd = (
            self.env["ir.model.data"]
            .sudo()
            .search([("model", "=", "res.groups"), ("res_id", "=", new_group.id)], limit=1)
        )
        self.assertTrue(imd)
        self.assertTrue(imd.studio)
        self.assertTrue(imd.noupdate)
        self.assertEqual(imd.module, "studio_customization")

        # Editing an existing standard record locks noupdate=True & studio=True
        std_view = self.env.ref("base.view_partner_form")
        std_imd = (
            self.env["ir.model.data"]
            .sudo()
            .search([("model", "=", "ir.ui.view"), ("res_id", "=", std_view.id)], limit=1)
        )
        std_view.with_context(studio=True).write({"priority": std_view.priority})
        self.assertTrue(std_imd.studio)
        self.assertTrue(std_imd.noupdate)

    def test_app_creator_14_features_scaffolding(self):
        model_rec, extra_cfg = self.env["ir.model"].studio_model_create(
            "Fleet Asset",
            options={
                "use_mail": True,
                "use_active": True,
                "use_sequence": True,
                "use_responsible": True,
                "use_partner": True,
                "use_company": True,
                "use_notes": True,
                "use_date": True,
                "use_double_dates": True,
                "use_value": True,
                "use_image": True,
                "lines": True,
                "use_stages": True,
                "use_tags": True,
            },
        )
        self.assertTrue(model_rec.model.startswith("x_fleet_asset"))
        self.assertTrue(model_rec.is_mail_thread)
        self.assertTrue(model_rec.is_mail_activity)
        self.assertEqual(len(extra_cfg), 2)  # Stages + Tags config models

        created_fields = set(self.env[model_rec.model]._fields.keys())
        for expected in (
            "x_name",
            "x_active",
            "x_studio_sequence",
            "x_studio_user_id",
            "x_studio_partner_id",
            "x_studio_partner_phone",
            "x_studio_partner_email",
            "x_studio_company_id",
            "x_studio_notes",
            "x_studio_date",
            "x_studio_date_start",
            "x_studio_date_stop",
            "x_studio_currency_id",
            "x_studio_value",
            "x_studio_image",
            "x_studio_stage_id",
            "x_studio_priority",
            "x_studio_color",
            "x_studio_kanban_state",
            "x_studio_tag_ids",
        ):
            self.assertIn(expected, created_fields, f"Missing scaffolded field {expected}")

        views = self.env["ir.ui.view"].sudo().search([("model", "=", model_rec.model)])
        view_types = set(views.mapped("type"))
        for vt in (
            "form",
            "list",
            "search",
            "kanban",
            "calendar",
            "gantt",
            "pivot",
            "graph",
            "map",
        ):
            self.assertIn(vt, view_types)

        rec = self.env[model_rec.model].create({"x_name": "Delivery Van #1"})
        self.assertEqual(rec.x_name, "Delivery Van #1")
        self.assertTrue(rec.x_studio_stage_id)

    def test_broken_studio_xpath_skipped_outside_studio(self):
        base_form = self.env.ref("base.view_partner_form")
        broken_view = (
            self.env["ir.ui.view"]
            .sudo()
            .with_context(studio=True)
            .create(
                {
                    "name": "Odoo Studio: broken xpath test",
                    "model": "res.partner",
                    "type": "form",
                    "inherit_id": base_form.id,
                    "mode": "extension",
                    "priority": 99,
                    "arch": "<data/>",
                }
            )
        )
        # Simulate a base view upgrade removing a field that an existing Studio view targets
        broken_arch = (
            '<data><xpath expr="//field[@name=\'nonexistent_xyz_field\']" '
            'position="after"><field name="ref"/></xpath></data>'
        )
        self.env.cr.execute(
            "UPDATE ir_ui_view SET arch_db = jsonb_build_object('en_US', %s) WHERE id = %s",
            (broken_arch, broken_view.id),
        )
        self.env.invalidate_all()
        self.env.transaction.invalidate_ormcache("templates")
        # Outside Studio mode, get_views skips the broken Studio spec cleanly
        res = self.env["res.partner"].get_views([(base_form.id, "form")])
        self.assertIn("form", res["views"])
        broken_view.unlink()

    def test_approval_rules_validation_exclusivity_and_interception(self):
        rule_model = self.env["studio.approval.rule"]
        partner_model = self.env["ir.model"].sudo().search([("model", "=", "res.partner")], limit=1)
        rule_model_rec = (
            self.env["ir.model"].sudo().search([("model", "=", "studio.approval.rule")], limit=1)
        )

        # Forbidden targets raise ValidationError
        with self.assertRaises(ValidationError):
            rule_model.create({"model_id": rule_model_rec.id, "method": "create_rule"})
        with self.assertRaises(ValidationError):
            rule_model.create({"model_id": partner_model.id, "method": "_compute_display_name"})
        with self.assertRaises(ValidationError):
            rule_model.create({"model_id": partner_model.id, "method": "write"})

        # Create 2-step exclusive approval on res.partner.action_archive
        partner_groups = [
            self.env.ref("base.group_user").id,
            self.env.ref("base.group_partner_manager").id,
        ]
        user_a = self.env["res.users"].create(
            {
                "name": "Approver Alpha",
                "login": "studio_approver_alpha",
                "email": "alpha@example.com",
                "group_ids": [(6, 0, partner_groups)],
            }
        )
        user_b = self.env["res.users"].create(
            {
                "name": "Approver Beta",
                "login": "studio_approver_beta",
                "email": "beta@example.com",
                "group_ids": [(6, 0, partner_groups)],
            }
        )
        partner = self.env["res.partner"].create({"name": "Approval Test Partner"})

        rule1 = rule_model.create(
            {
                "model_id": partner_model.id,
                "method": "action_archive",
                "message": "Step 1 sign-off",
                "notification_order": "1",
                "exclusive_user": True,
                "approver_ids": [(6, 0, [user_a.id])],
            }
        )
        rule2 = rule_model.create(
            {
                "model_id": partner_model.id,
                "method": "action_archive",
                "message": "Step 2 final sign-off",
                "notification_order": "2",
                "approver_ids": [(6, 0, [user_a.id, user_b.id])],
            }
        )

        # Non-approver calling action_archive is blocked on server & schedules To-Do activity
        blocked = partner.with_user(user_b).action_archive()
        self.assertIsInstance(blocked, dict)
        self.assertEqual(blocked.get("tag"), "display_notification")
        self.assertTrue(partner.active, "Partner must remain active while approval is missing")

        # Approver Alpha approves Step 1
        entry_id = rule1.with_user(user_a).set_approval(partner.id, True)
        self.assertTrue(entry_id)

        # Exclusive Approval forbids Alpha from also approving Step 2
        with self.assertRaises(UserError):
            rule2.with_user(user_a).set_approval(partner.id, True)

        # Entries cannot be edited (immutable audit log)
        entry = self.env["studio.approval.entry"].sudo().browse(entry_id)
        with self.assertRaises(AccessError):
            entry.with_user(user_a).write({"approved": False})

        # Deleting a rule with entries is blocked
        with self.assertRaises(UserError):
            rule1.unlink()

        # Beta approves Step 2 -> now action_archive succeeds!
        rule2.with_user(user_b).set_approval(partner.id, True)
        partner.with_user(user_b).action_archive()
        self.assertFalse(partner.active)

        # Beta (step 2 validator) can revoke Step 1 entry
        self.assertTrue(rule1.with_user(user_b).delete_approval(partner.id))

        # Clean up entries and rules
        self.env["studio.approval.entry"].sudo().search(
            [("rule_id", "in", [rule1.id, rule2.id])]
        ).unlink()
        (rule1 | rule2).unlink()


@tagged("post_install", "-at_install")
class TestWebStudioHttpAndExport(HttpCase):
    """Verify Studio HTTP/JSON-RPC endpoints, security enforcement, and ZIP export."""

    def test_edit_view_companion_fields_and_zip_export(self):
        self.authenticate("admin", "admin")
        base_form = self.env.ref("base.view_partner_form")

        # 1. Edit view adding a File field -> auto-creates companion *_filename field (R4)
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {
                "view_id": base_form.id,
                "model": "res.partner",
                "operations": [
                    {
                        "type": "add",
                        "target": {"xpath_info": "//field[@name='vat']"},
                        "position": "after",
                        "node": {
                            "tag": "field",
                            "attrs": {},
                            "field_description": {
                                "name": "x_studio_contract_doc",
                                "type": "binary",
                                "string": "Contract Document",
                            },
                        },
                    }
                ],
            },
        }
        resp = self.url_open(
            "/web_studio/edit_view",
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn("error", body)
        self.assertIn("x_studio_contract_doc", self.env["res.partner"]._fields)
        self.assertIn("x_studio_contract_doc_filename", self.env["res.partner"]._fields)

        # 2. Create a custom Studio model + export ZIP via /web_studio/export
        custom_model, _extra = self.env["ir.model"].studio_model_create(
            "Export Widget",
            {"use_active": True, "use_sequence": True, "use_mail": False},
        )
        self.assertTrue(custom_model.exists())
        wiz = self.env["studio.export.wizard"].create({})
        exp_resp = self.url_open(f"/web_studio/export?active_id={wiz.id}")
        self.assertEqual(exp_resp.status_code, 200)
        self.assertIn("application/zip", exp_resp.headers.get("Content-Type", ""))
        zf = zipfile.ZipFile(io.BytesIO(exp_resp.content))
        names = set(zf.namelist())
        self.assertIn("studio_customization/__manifest__.py", names)
        self.assertIn("studio_customization/__init__.py", names)
        self.assertTrue(any(n.startswith("studio_customization/data/") for n in names))

        # Verify topological manifest order: ir_model before ir_model_fields before ir_access/views
        import ast

        manifest_dict = ast.literal_eval(
            zf.read("studio_customization/__manifest__.py").decode("utf-8")
        )
        data_list = manifest_dict.get("data", [])
        self.assertIn("data/ir_model.xml", data_list)
        self.assertIn("data/ir_model_fields.xml", data_list)
        self.assertIn("data/ir_access.xml", data_list)
        self.assertLess(data_list.index("data/ir_model.xml"), data_list.index("data/ir_access.xml"))
        self.assertLess(
            data_list.index("data/ir_model.xml"), data_list.index("data/ir_model_fields.xml")
        )
        self.assertLess(
            data_list.index("data/ir_model_fields.xml"), data_list.index("data/ir_access.xml")
        )

        # Round-trip import through Community's module importer onto a clean state
        # (remove exported records first so every XMLID must be created from scratch)
        custom_model_name = custom_model.model
        with self.env.cr.savepoint():
            imd_rows = (
                self.env["ir.model.data"]
                .sudo()
                .search([("module", "=", "studio_customization")])
            )
            imd_pairs = [(r.model, r.res_id) for r in imd_rows]
            for mod_name in (
                "ir.default",
                "ir.ui.menu",
                "ir.actions.act_window",
                "ir.ui.view",
                "ir.access",
                "ir.model.fields",
                "ir.model",
            ):
                ids = [res_id for model, res_id in imd_pairs if model == mod_name]
                if ids and mod_name in self.env:
                    self.env[mod_name].sudo().browse(ids).exists().unlink()
            imd_rows.exists().unlink()
            self.env["ir.module.module"]._import_zipfile(
                io.BytesIO(exp_resp.content), force=True
            )
            recreated = (
                self.env["ir.model"]
                .sudo()
                .search([("model", "=", custom_model_name)], limit=1)
            )
            self.assertTrue(
                recreated,
                "Round-trip ZIP import must recreate exported custom model",
            )
            self.assertIn(
                "x_name",
                recreated.field_id.mapped("name"),
                "Round-trip ZIP import must recreate x_name on custom model",
            )

        # 3. Restore default view cleanly removes the Studio extension view
        restore_payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {"view_id": base_form.id},
        }
        r_resp = self.url_open(
            "/web_studio/restore_default_view",
            data=json.dumps(restore_payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(r_resp.status_code, 200)
        self.assertNotIn("error", r_resp.json())

        # 4. Non-admin internal user is denied /web_studio/export
        regular = self.env["res.users"].create(
            {
                "name": "Regular Studio Blocked User",
                "login": "studio_regular_blocked",
                "password": "studio_regular_blocked",
                "email": "regular_blocked@example.com",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        self.authenticate(regular.login, regular.login)
        denied = self.url_open("/web_studio/export")
        self.assertIn(denied.status_code, (403, 500))
