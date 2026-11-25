# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(TransactionCase):
    """The multi-company row of ir.access.csv (a record rule up to 19.0)
    keeps an accounting manager of one company away from the rate providers
    of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "Rates company A"})
        cls.company_b = cls.env["res.company"].create({"name": "Rates company B"})
        cls.mc_user = new_test_user(
            cls.env,
            login="rate_provider_mc_user",
            groups="base.group_user,account.group_account_manager",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )

    def test_rate_provider(self):
        provider_a, provider_b = (
            self.env["res.currency.rate.provider"].create(
                {
                    "company_id": company.id,
                    "currency_ids": [Command.set(self.env.ref("base.USD").ids)],
                }
            )
            for company in (self.company_a, self.company_b)
        )
        as_user = provider_a.with_user(self.mc_user)
        self.assertEqual(
            as_user.search([("id", "in", (provider_a | provider_b).ids)]), as_user
        )
        self.assertEqual(
            as_user.read(["company_id"])[0]["company_id"][0], self.company_a.id
        )
        with self.assertRaises(AccessError):
            provider_b.with_user(self.mc_user).read(["company_id"])
