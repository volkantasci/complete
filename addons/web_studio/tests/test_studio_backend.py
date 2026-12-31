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
            "<data><xpath expr=\"//field[@name='nonexistent_xyz_field']\" "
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

    def test_r23_sms_template_and_server_action_export(self):
        sms = (
            self.env["sms.template"]
            .with_context(studio=True)
            .create(
                {
                    "name": "Studio SMS Notice",
                    "model_id": self.env["ir.model"]._get("res.partner").id,
                    "body": "Hello {{ object.name }}",
                    "lang": "en_US",
                }
            )
        )
        imd = (
            self.env["ir.model.data"]
            .sudo()
            .search([("model", "=", "sms.template"), ("res_id", "=", sms.id)], limit=1)
        )
        self.assertTrue(imd.studio, "sms.template must be a Studio-tracked model")
        self.assertTrue(imd.noupdate)

        partner_model = self.env["ir.model"].sudo().search([("model", "=", "res.partner")], limit=1)
        sms_action = (
            self.env["ir.actions.server"]
            .with_context(studio=True)
            .create(
                {
                    "name": "Studio Send SMS Notice",
                    "model_id": partner_model.id,
                    "state": "sms",
                    "sms_template_id": sms.id,
                }
            )
        )
        mail_action = (
            self.env["ir.actions.server"]
            .with_context(studio=True)
            .create(
                {
                    "name": "Studio Mail Post",
                    "model_id": partner_model.id,
                    "state": "mail_post",
                    "mail_post_autofollow": True,
                }
            )
        )
        from odoo.addons.web_studio.models.studio_export import build_studio_export_zip

        wiz = self.env["studio.export.wizard"].create({})
        zf = zipfile.ZipFile(io.BytesIO(build_studio_export_zip(self.env, wiz)))
        names = set(zf.namelist())
        self.assertIn("studio_customization/data/sms_template.xml", names)
        sms_xml = zf.read("studio_customization/data/sms_template.xml").decode("utf-8")
        for field in ("body", "lang", "model", "name"):
            self.assertIn(f'<field name="{field}"', sms_xml)
        self.assertIn("Hello {{ object.name }}", sms_xml)
        action_xml = zf.read("studio_customization/data/ir_actions_server.xml").decode("utf-8")
        self.assertIn(f'sms_template_id" ref="studio_customization.{imd.name}"', action_xml)
        self.assertIn('mail_post_autofollow" eval="True"', action_xml)
        self.assertNotIn('name="partner_ids"', action_xml)
        self.assertNotIn('name="activity_user_id"', action_xml)
        imd.exists().unlink()
        (sms_action | mail_action).unlink()
        sms.unlink()

    def test_r23_server_action_activity_fields_export(self):
        partner_model = self.env["ir.model"].sudo().search([("model", "=", "res.partner")], limit=1)
        activity_type = self.env["mail.activity.type"].search([], limit=1)
        action = (
            self.env["ir.actions.server"]
            .with_context(studio=True)
            .create(
                {
                    "name": "Studio Activity Action",
                    "model_id": partner_model.id,
                    "state": "next_activity",
                    "activity_type_id": activity_type.id if activity_type else False,
                    "activity_summary": "Call the partner",
                    "activity_note": "<p>Summary note</p>",
                    "activity_date_deadline_range": 4,
                    "activity_date_deadline_range_type": "weeks",
                    "activity_user_type": "specific",
                    "activity_user_field_name": "user_id",
                }
            )
        )
        from odoo.addons.web_studio.models.studio_export import build_studio_export_zip

        wiz = self.env["studio.export.wizard"].create({})
        zf = zipfile.ZipFile(io.BytesIO(build_studio_export_zip(self.env, wiz)))
        action_xml = zf.read("studio_customization/data/ir_actions_server.xml").decode("utf-8")
        for field in (
            "activity_summary",
            "activity_note",
            "activity_date_deadline_range",
            "activity_date_deadline_range_type",
            "activity_user_type",
            "activity_user_field_name",
        ):
            self.assertIn(f'<field name="{field}"', action_xml)
        self.assertIn("Call the partner", action_xml)
        if activity_type:
            self.assertIn('name="activity_type_id"', action_xml)
        self.assertNotIn('name="activity_user_id"', action_xml)
        action.unlink()

    def test_r24_approval_check_without_governing_rule(self):
        partner_model = self.env["ir.model"].sudo().search([("model", "=", "res.partner")], limit=1)
        partner = self.env["res.partner"].create({"name": "R24 Target Partner"})
        rule = self.env["studio.approval.rule"].create(
            {
                "model_id": partner_model.id,
                "method": "action_archive",
                "domain": "[('id', '=', -1)]",
                "name": "R24 rule",
            }
        )
        viewer = self.env["res.users"].create(
            {
                "name": "R24 Viewer",
                "login": "r24_viewer",
                "email": "r24_viewer@example.com",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        partner_viewer = partner.with_user(viewer)
        with self.assertRaises(AccessError):
            partner_viewer.check_access("write")
        result = (
            self.env["studio.approval.rule"]
            .with_user(viewer)
            .check_approval("res.partner", partner.id, method="action_confirm")
        )
        self.assertTrue(result["approved"])
        self.assertEqual(result["rules"], [])
        self.assertEqual(result["entries"], [])
        with self.assertRaises(AccessError):
            self.env["studio.approval.rule"].with_user(viewer).check_approval(
                "res.partner", partner.id, method="action_archive"
            )
        admin = self.env.ref("base.user_admin")
        ok = (
            self.env["studio.approval.rule"]
            .with_user(admin)
            .check_approval("res.partner", partner.id, method="action_archive")
        )
        self.assertIn("approved", ok)
        rule.unlink()

    def test_r23_report_gallery_blacklist(self):
        from odoo.addons.web_studio.models.studio_export import NOT_EXPORTED_RELATIONS

        self.assertIn("partner_ids", NOT_EXPORTED_RELATIONS["ir.actions.server"])
        self.assertIn("activity_user_id", NOT_EXPORTED_RELATIONS["ir.actions.server"])

    def _make_studio_extension(self, arch):
        """Create a Studio extension view on base.view_partner_form with ``arch`` raw."""
        base_form = self.env.ref("base.view_partner_form")
        primary = base_form._get_closest_primary_view()
        studio_view = (
            self.env["ir.ui.view"]
            .sudo()
            .with_context(studio=True)
            .create(
                {
                    "name": "Odoo Studio: issue2 normalize test",
                    "model": "res.partner",
                    "type": "form",
                    "inherit_id": primary.id,
                    "mode": "extension",
                    "priority": 99,
                    "arch": "<data/>",
                }
            )
        )
        # Bypass write-time validation to simulate legacy/broken Studio arches.
        self.env.cr.execute(
            "UPDATE ir_ui_view SET arch_db = jsonb_build_object('en_US', %s) WHERE id = %s",
            (arch, studio_view.id),
        )
        self.env.invalidate_all()
        self.env.transaction.invalidate_ormcache("templates")
        return self.env["ir.ui.view"].sudo().browse(studio_view.id)

    def test_normalize_does_not_reapply_studio_arch(self):
        """Issue #2 item 1: normalize builds the base without the Studio view."""
        arch = (
            '<data><xpath expr="//field[@name=\'vat\']" position="attributes">'
            '<attribute name="invisible">1</attribute></xpath></data>'
        )
        studio_view = self._make_studio_extension(arch)
        try:
            result = studio_view.normalize()
            studio_view.invalidate_recordset()
            self.assertIn("//field[@name='vat']", result)
            self.assertIn("invisible", result)
            # Normalize must not have duplicated or re-applied the spec.
            self.assertEqual(result.count("<xpath"), 1)
            # Idempotent on a second pass.
            self.assertEqual(studio_view.normalize(), result)
            combined = studio_view.inherit_id.get_combined_arch()
            self.assertIn('invisible="1"', combined)
        finally:
            studio_view.unlink()

    def test_normalize_collapses_duplicate_xpath(self):
        """Issue #2 item 1: repeated identical xpath specs collapse to one."""
        spec = (
            '<xpath expr="//field[@name=\'vat\']" position="attributes">'
            '<attribute name="invisible">1</attribute></xpath>'
        )
        studio_view = self._make_studio_extension(f"<data>{spec}{spec}{spec}</data>")
        try:
            result = studio_view.normalize()
            studio_view.invalidate_recordset()
            self.assertEqual(result.count("<xpath"), 1)
            self.assertEqual(result.count('name="invisible"'), 1)
            # Second normalize is a no-op: the canonical arch is stable.
            self.assertEqual(studio_view.normalize(), result)
        finally:
            studio_view.unlink()

    def test_normalize_drops_stale_xpath(self):
        """Issue #2 item 1: canonicalization removes specs that no longer locate."""
        arch = (
            '<data><xpath expr="//field[@name=\'vat\']" position="after">'
            '<field name="ref"/></xpath>'
            '<xpath expr="//field[@name=\'removed_xyz_field\']" position="attributes">'
            '<attribute name="invisible">1</attribute></xpath></data>'
        )
        studio_view = self._make_studio_extension(arch)
        try:
            result = studio_view.normalize()
            studio_view.invalidate_recordset()
            self.assertNotIn("removed_xyz_field", result)
            self.assertIn("//field[@name='vat']", result)
            self.assertEqual(result.count("<xpath"), 1)
        finally:
            studio_view.unlink()

    def test_approval_and_studio_actions_carry_views(self):
        """Issue #2 item 3: transient act_window dicts carry views matching view_mode."""
        action = self.env["studio.approval.rule"].sudo().open_kanban_rules("res.partner")
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertIn("views", action)
        self.assertEqual(
            action["views"],
            [(False, mode) for mode in action["view_mode"].split(",")],
        )


@tagged("post_install", "-at_install")
class TestWebStudioHttpAndExport(HttpCase):
    """Verify Studio HTTP/JSON-RPC endpoints, security enforcement, and ZIP export."""

    def _jsonrpc(self, path, params):
        payload = {"jsonrpc": "2.0", "method": "call", "params": params}
        resp = self.url_open(
            path,
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn("error", body, body.get("error"))
        return body.get("result")

    def test_get_studio_action_views_match_view_mode(self):
        """Issue #2 item 3: every Studio section action carries views for its view_mode."""
        self.authenticate("admin", "admin")
        for action_name in (
            "reports",
            "automations",
            "webhooks",
            "actions_server",
            "access",
            "filters",
        ):
            result = self._jsonrpc(
                "/web_studio/get_studio_action",
                {"action_name": action_name, "model": "res.partner"},
            )
            self.assertEqual(result["type"], "ir.actions.act_window", action_name)
            self.assertIn("views", result, action_name)
            expected = [[False, mode] for mode in result["view_mode"].split(",")]
            self.assertEqual(result["views"], expected, action_name)

    def test_report_resources_include_parent_inherit_templates(self):
        """Issue #2 item 6: Sources includes parent templates reached via inherit_id."""
        self.authenticate("admin", "admin")
        env = self.env
        suffix = "issue2_sources_probe"
        root_key = f"issue2.{suffix}_root"
        parent_key = f"issue2.{suffix}_parent"
        child_key = f"issue2.{suffix}_child"
        view_model = env["ir.ui.view"].sudo().with_context(studio=True)
        parent = view_model.create(
            {
                "name": "Issue2 Sources Parent",
                "type": "qweb",
                "key": parent_key,
                "arch": f"<t t-name='{parent_key}'><div class='tax_totals'>parent</div></t>",
            }
        )
        view_model.create(
            {
                "name": "Issue2 Sources Child",
                "type": "qweb",
                "key": child_key,
                "inherit_id": parent.id,
                "mode": "extension",
                "arch": "<xpath expr='//div' position='inside'><span>child</span></xpath>",
            }
        )
        view_model.create(
            {
                "name": "Issue2 Sources Root",
                "type": "qweb",
                "key": root_key,
                "arch": f"<t t-name='{root_key}'><t t-call='{child_key}'/></t>",
            }
        )
        report = (
            env["ir.actions.report"]
            .sudo()
            .create(
                {
                    "name": "Issue2 Sources Report",
                    "model": "res.partner",
                    "report_type": "qweb-html",
                    "report_name": root_key,
                }
            )
        )
        try:
            resources = self._jsonrpc("/web_studio/get_report_resources", {"report_id": report.id})
            keys = {v["key"] for v in resources["views"]}
            self.assertIn(parent_key, keys, "Parent template must be walked via inherit_id")
            self.assertIn(child_key, keys)
        finally:
            report.unlink()
            view_model.search([("key", "in", [root_key, parent_key, child_key])]).unlink()

        # Real Sale report: sale.document_tax_totals inherits
        # account.document_tax_totals_template; the latter must be listed.
        sale_report = env.ref("sale.action_report_saleorder", raise_if_not_found=False)
        if sale_report:
            resources = self._jsonrpc(
                "/web_studio/get_report_resources", {"report_id": sale_report.id}
            )
            keys = {v["key"] for v in resources["views"]}
            self.assertIn("account.document_tax_totals_template", keys)

    def test_edit_view_same_anchor_preserves_field_order(self):
        """Issue #2 item 11: two fields added after the same anchor keep their order."""
        self.authenticate("admin", "admin")
        base_form = self.env.ref("base.view_partner_form")
        params = {
            "view_id": base_form.id,
            "model": "res.partner",
            "operations": [
                {
                    "type": "add",
                    "target": {"xpath_info": "//field[@name='vat']"},
                    "position": "after",
                    "node": {"tag": "field", "attrs": {"name": "active"}},
                },
                {
                    "type": "add",
                    "target": {"xpath_info": "//field[@name='vat']"},
                    "position": "after",
                    "node": {"tag": "field", "attrs": {"name": "create_date"}},
                },
            ],
        }
        res = self._jsonrpc("/web_studio/edit_view", params)
        arch = res.get("studio_view_arch", "")
        self.assertEqual(arch.count("<xpath"), 1, arch)
        self.assertLess(arch.index('name="active"'), arch.index('name="create_date"'), arch)
        combined = self.env["res.partner"].get_views([(base_form.id, "form")])["views"]["form"][
            "arch"
        ]
        self.assertLess(
            combined.index('name="active"'), combined.index('name="create_date"'), combined
        )
        self.assertLess(combined.index('name="vat"'), combined.index('name="active"'), combined)

    def test_edit_view_repeated_same_edit_does_not_duplicate_xpath(self):
        """Issue #2 item 1: repeating the identical edit does not clone the xpath."""
        self.authenticate("admin", "admin")
        base_form = self.env.ref("base.view_partner_form")
        params = {
            "view_id": base_form.id,
            "model": "res.partner",
            "operations": [
                {
                    "type": "attributes",
                    "target": {"xpath_info": "//field[@name='vat']"},
                    "new_attrs": {"invisible": "1"},
                }
            ],
        }
        first = self._jsonrpc("/web_studio/edit_view", params)
        params["studio_view_arch"] = first.get("studio_view_arch")
        second = self._jsonrpc("/web_studio/edit_view", params)
        arch = second.get("studio_view_arch", "")
        self.assertEqual(arch.count("<xpath"), 1, arch)
        self.assertEqual(arch.count('name="invisible"'), 1, arch)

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
                self.env["ir.model.data"].sudo().search([("module", "=", "studio_customization")])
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
            self.env["ir.module.module"]._import_zipfile(io.BytesIO(exp_resp.content), force=True)
            recreated = (
                self.env["ir.model"].sudo().search([("model", "=", custom_model_name)], limit=1)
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
