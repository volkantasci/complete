# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeModelsAndWizard(TransactionCase):
    """Verify invite wizard, favorites ordering, item stages, onboarding, and digest tips."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.owner_user = Users.create(
            {
                "name": "Knowledge Owner",
                "login": "k_owner_models",
                "email": "k_owner_models@example.com",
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
        cls.guest_partner = cls.env["res.partner"].create(
            {"name": "External Reviewer", "email": "external_reviewer@example.com"}
        )
        cls.teammate = Users.create(
            {
                "name": "Knowledge Teammate",
                "login": "k_teammate_models",
                "email": "k_teammate_models@example.com",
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

    def test_invite_wizard_grants_access_and_queues_emails(self):
        Article = self.env["knowledge.article"].with_user(self.owner_user)
        private_doc = Article.create(
            {
                "name": "Partner Proposal",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.owner_user.partner_id.id, "permission": "write"}),
                ],
            }
        )
        self.assertEqual(private_doc.category, "private")

        wizard = (
            self.env["knowledge.invite"]
            .with_user(self.owner_user)
            .create(
                {
                    "article_id": private_doc.id,
                    "partner_ids": [(6, 0, [self.guest_partner.id, self.teammate.partner_id.id])],
                    "permission": "read",
                    "message": "Please review section 2 before Friday.",
                }
            )
        )
        mail_before = self.env["mail.mail"].sudo().search_count([])
        wizard.action_invite_members()
        mail_after = self.env["mail.mail"].sudo().search_count([])
        self.assertGreaterEqual(mail_after, mail_before + 2)

        # Article promoted from private -> shared and both recipients have read access
        private_doc.invalidate_recordset()
        self.assertEqual(private_doc.category, "shared")
        teammate_view = private_doc.with_user(self.teammate)
        self.assertTrue(teammate_view.user_can_read)
        self.assertFalse(teammate_view.user_can_write)

        # Inviting an existing member again upgrades permission cleanly without duplicate rows
        wizard_upgrade = (
            self.env["knowledge.invite"]
            .with_user(self.owner_user)
            .create(
                {
                    "article_id": private_doc.id,
                    "partner_ids": [(6, 0, [self.teammate.partner_id.id])],
                    "permission": "write",
                }
            )
        )
        wizard_upgrade.action_invite_members()
        teammate_members = private_doc.sudo().article_member_ids.filtered(
            lambda m: m.partner_id == self.teammate.partner_id
        )
        self.assertEqual(len(teammate_members), 1)
        self.assertEqual(teammate_members.permission, "write")
        self.assertTrue(private_doc.with_user(self.teammate).user_can_write)

        # Read-only member cannot invoke invite wizard on an article they cannot edit
        ro_doc = Article.create(
            {
                "name": "Locked Spec",
                "internal_permission": "read",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.owner_user.partner_id.id, "permission": "write"}),
                ],
            }
        )
        with self.assertRaises(AccessError):
            self.env["knowledge.invite"].with_user(self.teammate).create(
                {
                    "article_id": ro_doc.id,
                    "partner_ids": [(6, 0, [self.guest_partner.id])],
                    "permission": "read",
                }
            ).action_invite_members()

    def test_favorites_ordering_and_per_user_isolation(self):
        Article = self.env["knowledge.article"].with_user(self.owner_user)
        a1 = Article.create({"name": "Alpha Guide", "internal_permission": "write"})
        a2 = Article.create({"name": "Beta Guide", "internal_permission": "write"})

        a1.action_toggle_favorite()
        a2.action_toggle_favorite()
        self.assertTrue(a1.is_user_favorite)
        self.assertTrue(a2.is_user_favorite)
        self.assertEqual(a1.favorite_count, 1)

        # Teammate's favorites are independent of owner's favorites
        self.assertFalse(a1.with_user(self.teammate).is_user_favorite)
        a1.with_user(self.teammate).action_toggle_favorite()
        a1.invalidate_recordset()
        self.assertEqual(a1.favorite_count, 2)

        # Reordering favorites updates user_favorite_sequence cleanly
        favs = (
            self.env["knowledge.article.favorite"]
            .with_user(self.owner_user)
            .search([("user_id", "=", self.owner_user.id), ("article_id", "in", [a1.id, a2.id])])
        )
        self.assertEqual(len(favs), 2)
        favs.filtered(lambda f: f.article_id == a2).write({"sequence": 1})
        favs.filtered(lambda f: f.article_id == a1).write({"sequence": 2})
        self.assertLess(a2.user_favorite_sequence, a1.user_favorite_sequence)

        # Articles directory SQL ordering puts current user's favorites strictly first (F4)
        a3_other_fav = Article.create({"name": "Gamma Other Fav", "internal_permission": "write"})
        a3_other_fav.with_user(self.teammate).action_toggle_favorite()
        a3_other_fav.with_user(self.env.user).action_toggle_favorite()
        a3_other_fav.invalidate_recordset()
        self.assertEqual(a3_other_fav.favorite_count, 2)
        ordered = Article.search(
            [("id", "in", [a1.id, a2.id, a3_other_fav.id])],
            order="is_user_favorite desc, user_favorite_sequence asc, favorite_count desc, id asc",
        )
        self.assertEqual(ordered.ids, [a2.id, a1.id, a3_other_fav.id])

        # Editing body as another user does NOT log Last Editor Name tracking noise (P2)
        self.assertNotIn("last_edition_user_name", Article._track_get_fields())
        msg_count_before = len(a1.sudo().message_ids)
        a1.with_user(self.teammate).write({"body": "<h1>Alpha Guide</h1><p>Updated by peer.</p>"})
        self.env.flush_all()
        self.assertEqual(len(a1.sudo().message_ids), msg_count_before)

        # Untoggling removes only the current user's favorite
        a1.action_toggle_favorite()
        self.assertFalse(a1.is_user_favorite)
        self.assertTrue(a1.with_user(self.teammate).is_user_favorite)

    def test_item_stages_user_onboarding_and_digest_tip(self):
        Article = self.env["knowledge.article"].with_user(self.owner_user)
        board = Article.create({"name": "Sprint Board", "internal_permission": "write"})
        stage_ids = board.create_default_item_stages()
        self.assertEqual(len(stage_ids), 3)

        # Calling create_default_item_stages again is idempotent
        stage_ids_again = board.create_default_item_stages()
        self.assertEqual(stage_ids_again, stage_ids)

        stages = self.env["knowledge.article.stage"].browse(stage_ids)
        self.assertEqual(stages.mapped("name"), ["New", "Ongoing", "Done"])
        self.assertTrue(stages[-1].fold)

        # Creating an item automatically assigns the parent's first stage
        auto_item = Article.create(
            {
                "name": "Prepare Release Notes",
                "parent_id": board.id,
                "is_article_item": True,
            }
        )
        self.assertEqual(auto_item.stage_id.id, stage_ids[0])

        # Downgrading the sole writer on a private article raises ValidationError;
        # leaving one's own private root article sends it to Trash.
        solo = Article.create(
            {
                "name": "Solo Private Note",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.owner_user.partner_id.id, "permission": "write"}),
                ],
            }
        )
        solo_member = solo.article_member_ids
        with self.assertRaises(ValidationError):
            solo.set_member_permission(solo_member.id, "read")
        leave_res = solo.remove_member(solo_member.id)
        self.assertTrue(leave_res.get("trashed"))
        self.assertFalse(solo.active)
        self.assertTrue(solo.to_delete)

        # New internal user automatically receives a favorited private welcome article
        new_user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Fresh Hire",
                    "login": "fresh_hire_k_onboard",
                    "email": "fresh_hire_k_onboard@example.com",
                    "group_ids": [
                        (
                            6,
                            0,
                            [
                                self.env.ref("base.group_user").id,
                                self.env.ref("base.group_user_regular").id,
                            ],
                        )
                    ],
                }
            )
        )
        welcome_arts = (
            self.env["knowledge.article"]
            .with_user(new_user)
            .search([("category", "=", "private"), ("is_user_favorite", "=", True)])
        )
        self.assertTrue(welcome_arts)
        self.assertIn("Fresh Hire", welcome_arts[0].name or "")

        # Digest tip record exists and renders safely
        tip = self.env.ref("knowledge.digest_tip_knowledge_0", raise_if_not_found=False)
        self.assertTrue(tip)
        self.assertTrue(tip.tip_description)
