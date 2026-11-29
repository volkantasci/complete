# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(TransactionCase):
    """The multi-company rows of ir.access.csv keep a user of one company
    away from the date ranges and date range types of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "Ranges company A"})
        cls.company_b = cls.env["res.company"].create({"name": "Ranges company B"})
        cls.mc_user = new_test_user(
            cls.env,
            login="date_range_mc_user",
            groups="base.group_user",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )
        cls.type_a, cls.type_b = (
            cls.env["date.range.type"].create(
                {"name": f"Fiscal year {company.name}", "company_id": company.id}
            )
            for company in (cls.company_a, cls.company_b)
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

    def test_date_range_type(self):
        self._assert_own_company_only(self.type_a, self.type_b)

    def test_date_range(self):
        range_a, range_b = (
            self.env["date.range"].create(
                {
                    "name": "FY2025",
                    "date_start": "2025-01-01",
                    "date_end": "2025-12-31",
                    "type_id": range_type.id,
                    "company_id": range_type.company_id.id,
                }
            )
            for range_type in (self.type_a, self.type_b)
        )
        self._assert_own_company_only(range_a, range_b)
