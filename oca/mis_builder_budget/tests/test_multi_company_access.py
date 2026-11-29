# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(TransactionCase):
    """The multi-company rows of ir.access.csv (record rules up to 19.0)
    keep a user of one company away from the budgets of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "Budget company A"})
        cls.company_b = cls.env["res.company"].create({"name": "Budget company B"})
        cls.mc_user = new_test_user(
            cls.env,
            login="mis_budget_mc_user",
            groups="base.group_user",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )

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

    def _budget_vals(self, company):
        return {
            "name": f"Budget {company.name}",
            "date_from": "2026-01-01",
            "date_to": "2026-12-31",
            "company_id": company.id,
        }

    def test_budget_by_kpi(self):
        report = self.env["mis.report"].create({"name": "MC budget report"})
        budget_a, budget_b = (
            self.env["mis.budget"].create(
                dict(self._budget_vals(company), report_id=report.id)
            )
            for company in (self.company_a, self.company_b)
        )
        self._assert_own_company_only(budget_a, budget_b)

    def test_budget_by_account(self):
        budget_a, budget_b = (
            self.env["mis.budget.by.account"].create(self._budget_vals(company))
            for company in (self.company_a, self.company_b)
        )
        self._assert_own_company_only(budget_a, budget_b)
