# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(TransactionCase):
    """The two multi-company rows of ir.access.csv (record rules up to 19.0)
    keep a user of one company away from the closings and closing templates
    of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "FYC company A"})
        cls.company_b = cls.env["res.company"].create({"name": "FYC company B"})
        cls.mc_user = new_test_user(
            cls.env,
            login="fyc_mc_user",
            groups="base.group_user,account.group_account_manager",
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

    def test_closing_template(self):
        chart = self.env["account.chart.template"]._select_chart_template()[0][0]
        Template = self.env["account.fiscalyear.closing.template"]
        template_a, template_b = (
            Template.create(
                {
                    "name": f"Closing {company.name}",
                    "company_id": company.id,
                    "chart_template": chart,
                }
            )
            for company in (self.company_a, self.company_b)
        )
        self._assert_own_company_only(template_a, template_b)

    def test_closing(self):
        Closing = self.env["account.fiscalyear.closing"]
        closing_a, closing_b = (
            Closing.create(
                {
                    "name": "2025",
                    "company_id": company.id,
                    "year": 2025,
                    "date_start": "2025-01-01",
                    "date_end": "2025-12-31",
                    "date_opening": "2026-01-01",
                }
            )
            for company in (self.company_a, self.company_b)
        )
        self._assert_own_company_only(closing_a, closing_b)
