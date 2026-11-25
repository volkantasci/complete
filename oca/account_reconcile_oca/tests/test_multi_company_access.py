# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(AccountTestInvoicingCommon):
    """The multi-company row of ir.access.csv (a record rule up to 19.0)
    keeps an accountant of one company away from the accounts to reconcile
    of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.company_data["company"]
        cls.company_data_b = cls.setup_other_company(name="Reconcile B")
        cls.company_b = cls.company_data_b["company"]
        cls.mc_user = new_test_user(
            cls.env,
            login="reconcile_mc_user",
            groups="base.group_user,account.group_account_user",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )
        for company in (cls.company_a, cls.company_b):
            invoice = cls.init_invoice(
                "out_invoice",
                partner=cls.partner_a,
                invoice_date="2026-01-15",
                amounts=[100.0],
                company=company,
            )
            invoice.action_post()

    def test_account_reconcile(self):
        Reconcile = self.env["account.account.reconcile"].with_context(
            active_test=False
        )
        record_a = Reconcile.search([("company_id", "=", self.company_a.id)])
        record_b = Reconcile.search([("company_id", "=", self.company_b.id)])
        self.assertTrue(record_a)
        self.assertTrue(record_b)
        as_user = Reconcile.with_user(self.mc_user)
        self.assertEqual(
            as_user.search([("id", "in", (record_a | record_b).ids)]),
            record_a.with_user(self.mc_user),
        )
        self.assertEqual(
            {r["company_id"][0] for r in record_a.with_user(self.mc_user).read(
                ["company_id"]
            )},
            {self.company_a.id},
        )
        with self.assertRaises(AccessError):
            record_b.with_user(self.mc_user).read(["company_id"])
