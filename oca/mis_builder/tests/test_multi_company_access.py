# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(TransactionCase):
    """The multi-company row of ir.access.csv (a record rule up to 19.0)
    keeps a user of one company away from the report instances of
    another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "MIS company A"})
        cls.company_b = cls.env["res.company"].create({"name": "MIS company B"})
        cls.mc_user = new_test_user(
            cls.env,
            login="mis_mc_user",
            groups="base.group_user",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )

    def test_report_instance(self):
        report = self.env["mis.report"].create({"name": "MC report"})
        instance_a, instance_b = (
            self.env["mis.report.instance"].create(
                {
                    "name": f"Instance {company.name}",
                    "report_id": report.id,
                    "company_id": company.id,
                }
            )
            for company in (self.company_a, self.company_b)
        )
        as_user = instance_a.with_user(self.mc_user)
        self.assertEqual(
            as_user.search([("id", "in", (instance_a | instance_b).ids)]), as_user
        )
        self.assertEqual(
            as_user.read(["company_id"])[0]["company_id"][0], self.company_a.id
        )
        with self.assertRaises(AccessError):
            instance_b.with_user(self.mc_user).read(["company_id"])
