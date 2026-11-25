# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(AccountTestInvoicingCommon):
    """The multi-company row of ir.access.csv (a record rule up to 19.0)
    keeps a payment user of one company away from the payment orders of
    another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_data_b = cls.setup_other_company(name="Payment orders B")
        cls.mc_user = new_test_user(
            cls.env,
            login="payment_order_mc_user",
            groups="base.group_user,account.group_account_user,"
            "account_payment_order.group_account_payment",
            company_id=cls.company_data["company"].id,
            company_ids=[Command.set(cls.company_data["company"].ids)],
        )

    def test_payment_order(self):
        # The class user is not a payment user: create the orders as superuser.
        orders = self.env["account.payment.order"].sudo()
        for data in (self.company_data, self.company_data_b):
            mode = self.env["account.payment.mode"].create(
                {
                    "name": f"Transfer {data['company'].name}",
                    "company_id": data["company"].id,
                    "bank_account_link": "variable",
                    "payment_method_id": self.env.ref(
                        "account.account_payment_method_manual_out"
                    ).id,
                }
            )
            orders |= orders.create(
                {
                    "payment_type": "outbound",
                    "payment_mode_id": mode.id,
                    "journal_id": data["default_journal_bank"].id,
                }
            )
        orders = orders.sudo(False)
        order_a, order_b = orders
        self.assertEqual(order_b.company_id, self.company_data_b["company"])
        as_user = order_a.with_user(self.mc_user)
        self.assertEqual(as_user.search([("id", "in", orders.ids)]), as_user)
        self.assertEqual(
            as_user.read(["company_id"])[0]["company_id"][0],
            self.company_data["company"].id,
        )
        with self.assertRaises(AccessError):
            order_b.with_user(self.mc_user).read(["company_id"])
