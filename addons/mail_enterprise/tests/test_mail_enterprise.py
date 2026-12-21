# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMailEnterpriseFunctionalGroup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_model = cls.env["res.group.functional"]
        cls.internal_group = cls.env.ref("base.group_user")
        cls.system_group = cls.env.ref("base.group_system")
        cls.creator = cls.env["res.users"].create({
            "name": "Functional Creator",
            "login": "functional_creator_d10",
            "email": "functional.creator@example.com",
            "group_ids": [Command.set([cls.internal_group.id])],
        })
        cls.member = cls.env["res.users"].create({
            "name": "Functional Member",
            "login": "functional_member_d10",
            "email": "functional.member@example.com",
            "group_ids": [Command.set([cls.internal_group.id])],
        })
        cls.responsible = cls.env["res.users"].create({
            "name": "Functional Responsible",
            "login": "functional_responsible_d10",
            "email": "functional.responsible@example.com",
            "group_ids": [Command.set([cls.internal_group.id])],
        })

    def _create_group(self, user=None, **vals):
        values = {"name": "Compliance & Audit Desk"}
        values.update(vals)
        return self.group_model.with_user(user or self.creator).create(values)

    def test_responsible_auto_membership_and_avatar(self):
        group = self._create_group(
            responsible_ids=[Command.set([self.creator.id])],
            user_ids=[Command.set([self.member.id])],
        )
        self.assertIn(self.creator, group.user_ids)
        self.assertIn(self.member, group.user_ids)
        self.assertTrue(group.image_1920, "A monogram SVG avatar should be generated.")
        avatar = bytes(group.image_1920)
        self.assertIn(b"<svg", avatar)
        self.assertIn(b">C</text>", avatar)
        self.env.cr.execute(
            "SELECT group_id, user_id FROM res_group_functional_users_rel WHERE group_id = %s",
            [group.id],
        )
        rows = set(self.env.cr.fetchall())
        self.assertIn((group.id, self.creator.id), rows)
        self.assertIn((group.id, self.member.id), rows)

    def test_responsible_inverse_adds_members_without_removing(self):
        group = self._create_group()
        group.with_user(self.creator).write({
            "responsible_ids": [Command.link(self.responsible.id)],
        })
        self.assertIn(self.responsible, group.user_ids)
        group.with_user(self.creator).write({
            "responsible_ids": [Command.unlink(self.responsible.id)],
        })
        self.assertNotIn(self.responsible, group.responsible_ids)
        self.assertIn(self.responsible, group.user_ids)

    def test_acl_responsible_write_and_read_only_members(self):
        group = self._create_group(
            responsible_ids=[Command.set([self.creator.id])],
            user_ids=[Command.set([self.member.id])],
        )
        self.assertEqual(group.with_user(self.member).name, "Compliance & Audit Desk")
        with self.assertRaises(AccessError):
            group.with_user(self.member).write({"name": "Unauthorized"})
        with self.assertRaises(AccessError):
            group.with_user(self.member).unlink()
        group.with_user(self.creator).write({"name": "Compliance Desk"})
        self.assertEqual(group.with_user(self.member).name, "Compliance Desk")
        group.with_user(self.creator).unlink()

    def test_system_administrator_full_crud(self):
        admin = self.env.ref("base.user_admin")
        group = self._create_group(
            user=self.creator,
            name="Responsible Created",
            responsible_ids=[Command.set([self.creator.id])],
        )
        group.with_user(admin).write({"name": "Administrator Updated"})
        self.assertEqual(group.name, "Administrator Updated")
        group.with_user(admin).unlink()

    def test_view_action_and_documents_coexistence(self):
        form_view = self.env.ref("mail_enterprise.res_group_functional_view_form")
        list_view = self.env.ref("mail_enterprise.res_group_functional_view_list")
        action = self.env.ref("mail_enterprise.res_group_functional_action")
        self.assertEqual(form_view.model, "res.group.functional")
        self.assertEqual(list_view.model, "res.group.functional")
        self.assertEqual(action.res_model, "res.group.functional")
        self.assertIn("many2many_tags_res_group_users", form_view.arch_db)
        self.assertIn("responsible_ids", form_view.arch_db)
        documents = self.env["ir.module.module"].search(
            [("name", "=", "documents"), ("state", "=", "installed")],
            limit=1,
        )
        if documents:
            self.assertIn("partner_ids", self.group_model._fields)
            self.assertTrue(
                self.env.ref("documents.group_functional_action", raise_if_not_found=False)
            )
        self.assertIn("user_ids", self.group_model._fields)
        self.assertEqual(self.group_model._fields["name"].translate, True)
        self.assertEqual(self.group_model._fields["name"].string, "Group Name")

    def test_no_warranty_telemetry_extension(self):
        if "publisher_warranty.contract" in self.env.registry:
            contract_cls = type(self.env["publisher_warranty.contract"])
            self.assertNotIn(
                "mail_enterprise",
                str(contract_cls.__module__),
            )
