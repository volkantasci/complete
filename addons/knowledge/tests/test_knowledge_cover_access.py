# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeCoverAccess(TransactionCase):
    """Verify R28/R29 cover read checks, token refresh and cover access rules."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.alice = Users.create(
            {
                "name": "Cover Alice",
                "login": "cover_alice_k",
                "email": "cover_alice_k@example.com",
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
        cls.bob = Users.create(
            {
                "name": "Cover Bob",
                "login": "cover_bob_k",
                "email": "cover_bob_k@example.com",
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
        cls.portal = Users.create(
            {
                "name": "Cover Portal",
                "login": "cover_portal_k",
                "email": "cover_portal_k@example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_portal").id])],
            }
        )

    def _make_cover(self, user, name="cover.png"):
        att = (
            self.env["ir.attachment"]
            .with_user(user)
            .create({"name": name, "raw": b"\x89PNG\r\n\x1a\ncover"})
        )
        return self.env["knowledge.cover"].with_user(user).create({"attachment_id": att.id})

    def _make_article(self, user, name, member_perm="write"):
        return (
            self.env["knowledge.article"]
            .with_user(user)
            .create(
                {
                    "name": name,
                    "internal_permission": "none",
                    "article_member_ids": [
                        (0, 0, {"partner_id": user.partner_id.id, "permission": member_perm})
                    ],
                }
            )
        )

    def test_cover_read_rules(self):
        Cover = self.env["knowledge.cover"]
        alice_article = self._make_article(self.alice, "Alice Article")
        alice_cover = self._make_cover(self.alice, "alice.png")
        alice_article.write({"cover_image_id": alice_cover.id})

        # Alice (author) reads her linked cover; Bob (non-member) cannot.
        alice_cover.with_user(self.alice).check_access("read")
        with self.assertRaises(AccessError):
            alice_cover.with_user(self.bob).check_access("read")
        self.assertFalse(alice_cover.with_user(self.bob).has_access("read"))
        self.assertEqual(
            Cover.with_user(self.bob).search([("id", "=", alice_cover.id)]),
            Cover,
        )
        self.assertEqual(
            Cover.with_user(self.alice).search([("id", "=", alice_cover.id)]),
            alice_cover,
        )

        # Bob is added as reader -> cover becomes readable for Bob.
        self.env["knowledge.article.member"].sudo().create(
            {
                "article_id": alice_article.id,
                "partner_id": self.bob.partner_id.id,
                "permission": "read",
            }
        )
        alice_cover.with_user(self.bob).check_access("read")

        # Article-less covers: own is readable, another user's is not.
        bob_own_cover = self._make_cover(self.bob, "bob.png")
        bob_own_cover.with_user(self.bob).check_access("read")
        with self.assertRaises(AccessError):
            bob_own_cover.with_user(self.alice).check_access("read")
        self.assertEqual(
            Cover.with_user(self.bob).search([("id", "=", bob_own_cover.id)]).id,
            bob_own_cover.id,
        )

        # Portal users get no cover rows at all.
        for op in ("read", "write", "unlink"):
            with self.assertRaises(AccessError):
                alice_cover.with_user(self.portal).check_access(op)
        with self.assertRaises(AccessError):
            self.env["knowledge.cover"].with_user(self.portal).create(
                {"attachment_id": bob_own_cover.attachment_id.id}
            )

    def test_cover_link_and_write_guards(self):
        Article = self.env["knowledge.article"]
        alice_article = self._make_article(self.alice, "Alice Guarded")
        bob_cover = self._make_cover(self.bob, "bob_private.png")
        alice_cover = self._make_cover(self.alice, "alice_own.png")
        alice_article.write({"cover_image_id": alice_cover.id})

        # Bob cannot link Alice's unreadable cover on create or write.
        with self.assertRaises(AccessError):
            Article.with_user(self.bob).create(
                {"name": "Bob Bad Cover", "cover_image_id": alice_cover.id}
            )
        bob_article = Article.with_user(self.bob).create(
            {"name": "Bob Own Article"}
        )
        with self.assertRaises(AccessError):
            bob_article.write({"cover_image_id": alice_cover.id})

        # Context default cover is also checked.
        with self.assertRaises(AccessError):
            Article.with_user(self.bob).with_context(
                default_cover_image_id=alice_cover.id
            ).create({"name": "Bob Default Cover"})

        # Bob cannot write or unlink Alice's cover (readable or not).
        with self.assertRaises(AccessError):
            alice_cover.with_user(self.bob).write({"attachment_id": alice_cover.attachment_id.id})
        with self.assertRaises(AccessError):
            alice_cover.with_user(self.bob).unlink()
        with self.assertRaises(AccessError):
            bob_cover.with_user(self.alice).write({"attachment_id": bob_cover.attachment_id.id})

        # Alice can write her own cover linked to her writable article.
        alice_cover.with_user(self.alice).write({"article_ids": [(4, alice_article.id)]})

        # Portal cannot write or unlink a cover.
        with self.assertRaises(AccessError):
            alice_cover.with_user(self.portal).write({"article_ids": [(4, alice_article.id)]})
        with self.assertRaises(AccessError):
            alice_cover.with_user(self.portal).unlink()

        # System administrators retain full access.
        self.env["knowledge.cover"].sudo().browse(bob_cover.id).write(
            {"article_ids": [(4, bob_article.id)]}
        )
        self.env["knowledge.cover"].sudo().browse(bob_cover.id).unlink()

    def test_cover_write_refreshes_token_and_archive_hides(self):
        alice_article = self._make_article(self.alice, "Alice Token Article")
        alice_cover = self._make_cover(self.alice, "token.png")
        alice_article.write({"cover_image_id": alice_cover.id})
        old_url = alice_cover.attachment_url
        old_token = alice_cover.attachment_id.access_token
        self.assertTrue(old_token)
        self.assertIn(old_token, old_url)

        # Any cover write regenerates the attachment token; the URL stays valid
        # with the refreshed token while the old token no longer matches.
        alice_cover.write({"attachment_id": alice_cover.attachment_id.id})
        self.assertNotEqual(alice_cover.attachment_id.access_token, old_token)
        self.assertIn(alice_cover.attachment_id.access_token, alice_cover.attachment_url)
        self.assertNotEqual(alice_cover.attachment_url, old_url)

        # When the only linked article is trashed/archived the cover and its
        # attachment are no longer readable for non-members.
        alice_article.action_send_to_trash()
        self.assertFalse(alice_article.active)
        with self.assertRaises(AccessError):
            alice_cover.with_user(self.bob).check_access("read")
        with self.assertRaises(AccessError):
            alice_cover.attachment_id.with_user(self.bob).check_access("read")
