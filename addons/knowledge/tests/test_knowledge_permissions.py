# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgePermissions(TransactionCase):
    """Test Knowledge permissions inheritance, desync, guards, Trash & portal rules."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.user_a = Users.create(
            {
                "name": "Alice Writer",
                "login": "alice_knowledge@example.com",
                "email": "alice_knowledge@example.com",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("base.group_user_regular").id,
                        ],
                    )
                ],
            }
        )
        cls.user_b = Users.create(
            {
                "name": "Bob Colleague",
                "login": "bob_knowledge@example.com",
                "email": "bob_knowledge@example.com",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("base.group_user_regular").id,
                        ],
                    )
                ],
            }
        )
        cls.user_portal = Users.create(
            {
                "name": "Paula Guest",
                "login": "paula_knowledge@example.com",
                "email": "paula_knowledge@example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_portal").id])],
            }
        )

    def test_inheritance_desynchronization_and_restore(self):
        Article = self.env["knowledge.article"]
        root = Article.with_user(self.user_a).create(
            {
                "name": "Company Handbook",
                "internal_permission": "write",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.user_a.partner_id.id, "permission": "write"}),
                ],
            }
        )
        child = Article.with_user(self.user_a).create(
            {
                "name": "Finance Notes",
                "parent_id": root.id,
            }
        )
        self.assertEqual(child.inherited_permission, "write")
        self.assertEqual(child.with_user(self.user_b).user_permission, "write")

        # Downgrading internal_permission on child triggers desynchronization
        child.with_user(self.user_a).set_internal_permission("none")
        self.assertTrue(child.is_desynchronized)
        self.assertEqual(child.inherited_permission, "none")
        self.assertEqual(child.with_user(self.user_b).user_permission, "none")
        self.assertEqual(child.with_user(self.user_a).user_permission, "write")

        # Add portal guest explicitly on child before restoring
        child.with_user(self.user_a).invite_members(self.user_portal.partner_id, "read")
        self.assertEqual(child.with_user(self.user_portal).user_permission, "read")

        # Restore re-syncs internal permission while preserving higher child-specific portal grant
        child.with_user(self.user_a).restore_article_access()
        self.assertFalse(child.is_desynchronized)
        self.assertEqual(child.inherited_permission, "write")
        self.assertEqual(child.with_user(self.user_b).user_permission, "write")
        self.assertEqual(child.with_user(self.user_portal).user_permission, "read")

    def test_last_writer_and_hierarchy_guards(self):
        Article = self.env["knowledge.article"]
        private_art = Article.with_user(self.user_a).create(
            {
                "name": "Solo Draft",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.user_a.partner_id.id, "permission": "write"}),
                ],
            }
        )
        sole_member = private_art.article_member_ids[:1]
        with self.assertRaises(ValidationError):
            private_art.with_user(self.user_a).set_member_permission(sole_member.id, "read")

        # Recursion guard
        child = Article.with_user(self.user_a).create(
            {"name": "Child Note", "parent_id": private_art.id}
        )
        with self.assertRaises(ValidationError):
            private_art.with_user(self.user_a).move_to(parent_id=child.id)

        # Article item parenting guard
        item = Article.with_user(self.user_a).create(
            {"name": "Item 1", "parent_id": private_art.id, "is_article_item": True}
        )
        with self.assertRaises(ValidationError):
            child.with_user(self.user_a).move_to(parent_id=item.id)

        # Orphaned article item restore guard
        private_art.with_user(self.user_a).action_send_to_trash()
        self.assertFalse(item.active)
        self.assertTrue(item.to_delete)
        with self.assertRaises(ValidationError):
            item.with_user(self.user_a).action_unarchive()

    def test_unwritable_descendant_detachment_trash_mail_and_autovacuum(self):
        Article = self.env["knowledge.article"]
        root = Article.with_user(self.user_a).create(
            {
                "name": "Engineering Hub",
                "internal_permission": "write",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.user_a.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": self.user_b.partner_id.id, "permission": "write"}),
                ],
            }
        )
        secret_child = Article.with_user(self.user_b).create(
            {"name": "Bob Restricted Child", "parent_id": root.id}
        )
        secret_child.with_user(self.user_b).set_internal_permission("none")
        # Remove Alice from secret_child so Alice cannot write to it
        alice_mem = secret_child.article_member_ids.filtered(
            lambda m: m.partner_id == self.user_a.partner_id
        )
        if alice_mem:
            secret_child.with_user(self.user_b).remove_member(alice_mem.id)

        mail_before = self.env["mail.mail"].sudo().search_count([])
        root.with_user(self.user_a).action_send_to_trash()
        mail_after = self.env["mail.mail"].sudo().search_count([])

        # Root is trashed; Bob's unwritable child was detached as standalone active root
        self.assertFalse(root.active)
        self.assertTrue(root.to_delete)
        self.assertTrue(secret_child.active)
        self.assertFalse(secret_child.parent_id)
        self.assertGreater(mail_after, mail_before, "Internal members should receive Trash email")

        # Autovacuum purges trashed articles older than retention horizon
        self.env.flush_all()
        old_date = fields.Datetime.now() - timedelta(days=45)
        self.env.cr.execute(
            "UPDATE knowledge_article SET write_date = %s WHERE id = %s",
            (old_date, root.id),
        )
        root.invalidate_recordset()
        Article._gc_trashed_articles()
        self.assertFalse(root.exists())

        # Autovacuum removes unreferenced covers
        att = (
            self.env["ir.attachment"]
            .sudo()
            .create({"name": "unused.png", "raw": b"\x89PNG\r\n\x1a\n"})
        )
        cover = self.env["knowledge.cover"].sudo().create({"attachment_id": att.id})
        self.env["knowledge.cover"]._gc_unused_covers()
        self.assertFalse(cover.exists())

    def test_portal_security_and_private_articles(self):
        Article = self.env["knowledge.article"]
        ws = Article.with_user(self.user_a).create(
            {"name": "Internal Workspace Only", "internal_permission": "write"}
        )
        self.assertFalse(ws.with_user(self.user_portal).user_has_access)

        # Portal cannot create Workspace root
        with self.assertRaises(AccessError):
            Article.with_user(self.user_portal).create(
                {"name": "Forbidden WS", "internal_permission": "write"}
            )

        # Portal can create and edit own Private article
        p_id = Article.with_user(self.user_portal).article_create(
            title="Portal Private Note", is_private=True
        )
        p_art = Article.with_user(self.user_portal).browse(p_id)
        self.assertEqual(p_art.category, "private")
        p_art.write({"name": "Updated Portal Note"})
        self.assertEqual(p_art.name, "Updated Portal Note")

        # Portal cannot modify restricted fields like internal_permission
        with self.assertRaises(AccessError):
            p_art.write({"internal_permission": "write"})

    def test_onboarding_article_and_partner_deletion_cleanup(self):
        new_user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Charlie Newcomer",
                    "login": "charlie_knowledge@example.com",
                    "email": "charlie_knowledge@example.com",
                    "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
                }
            )
        )
        welcome = (
            self.env["knowledge.article"]
            .sudo()
            .search(
                [
                    ("category", "=", "private"),
                    ("article_member_ids.partner_id", "=", new_user.partner_id.id),
                ]
            )
        )
        self.assertTrue(
            welcome, "New internal user must automatically get a Private welcome article"
        )
        self.assertEqual(welcome[:1].icon, "\U0001f44b")
        self.assertTrue(welcome[:1].with_user(new_user).is_user_favorite)

        # Deleting a partner removes their Private articles (R10)
        partner = self.env["res.partner"].create({"name": "Temp Partner"})
        priv = (
            self.env["knowledge.article"]
            .sudo()
            .create(
                {
                    "name": "Temp Partner Private",
                    "internal_permission": "none",
                    "article_member_ids": [
                        (0, 0, {"partner_id": partner.id, "permission": "write"})
                    ],
                }
            )
        )
        self.assertEqual(priv.category, "private")
        partner.unlink()
        self.assertFalse(priv.exists())
