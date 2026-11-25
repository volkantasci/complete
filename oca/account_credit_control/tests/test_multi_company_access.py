# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(AccountTestInvoicingCommon):
    """The multi-company rows of ir.access.csv (record rules up to 19.0)
    keep a user of one company away from the records of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.company_data["company"]
        cls.company_data_b = cls.setup_other_company(name="Credit control B")
        cls.company_b = cls.company_data_b["company"]
        cls.mc_user = new_test_user(
            cls.env,
            login="credit_control_mc_user",
            groups="base.group_user,"
            "account_credit_control.group_account_credit_control_manager",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )

    def _create_pair(self, model, vals_a, vals_b):
        Model = self.env[model].sudo()
        return Model.create(vals_a).sudo(False), Model.create(vals_b).sudo(False)

    def _assert_own_company_only(self, record_a, record_b):
        as_user = record_a.with_user(self.mc_user)
        self.assertEqual(
            as_user.search([("id", "in", (record_a | record_b).ids)]), as_user
        )
        self.assertEqual(
            as_user.read(["company_id"])[0]["company_id"][0], self.company_a.id
        )
        with self.assertRaises(AccessError):
            record_b.with_user(self.mc_user).read(["company_id"])

    def test_policy(self):
        policy_a, policy_b = self._create_pair(
            "credit.control.policy",
            {
                "name": "Policy A",
                "company_id": self.company_a.id,
                "account_ids": [
                    Command.set(self.company_data["default_account_receivable"].ids)
                ],
            },
            {
                "name": "Policy B",
                "company_id": self.company_b.id,
                "account_ids": [
                    Command.set(
                        self.company_data_b["default_account_receivable"].ids
                    )
                ],
            },
        )
        self._assert_own_company_only(policy_a, policy_b)

    def test_run(self):
        run_a, run_b = self._create_pair(
            "credit.control.run",
            {
                "date": "2026-01-31",
                "company_id": self.company_a.id,
                "policy_ids": [Command.clear()],
            },
            {
                "date": "2026-01-31",
                "company_id": self.company_b.id,
                "policy_ids": [Command.clear()],
            },
        )
        self._assert_own_company_only(run_a, run_b)

    def test_payment_action_type(self):
        type_a, type_b = self._create_pair(
            "res.partner.payment.action.type",
            {"name": "Call A", "company_id": self.company_a.id},
            {"name": "Call B", "company_id": self.company_b.id},
        )
        self._assert_own_company_only(type_a, type_b)
