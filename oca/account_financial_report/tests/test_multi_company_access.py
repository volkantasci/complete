# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(TransactionCase):
    """The multi-company row of ir.access.csv (a record rule up to 19.0)
    keeps a user of one company away from the age report configurations of
    another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "AFR company A"})
        cls.company_b = cls.env["res.company"].create({"name": "AFR company B"})
        cls.mc_user = new_test_user(
            cls.env,
            login="afr_mc_user",
            groups="base.group_user",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )

    def _create_config(self, company):
        return self.env["account.age.report.configuration"].create(
            {
                "name": f"Intervals {company.name}",
                "company_id": company.id,
                "line_ids": [Command.create({"name": "30", "inferior_limit": 30})],
            }
        )

    def test_age_report_configuration(self):
        config_a = self._create_config(self.company_a)
        config_b = self._create_config(self.company_b)
        self.assertEqual(config_b.company_id, self.company_b)
        Config = self.env["account.age.report.configuration"].with_user(self.mc_user)
        self.assertEqual(
            Config.search([("id", "in", (config_a | config_b).ids)]),
            config_a.with_user(self.mc_user),
        )
        self.assertEqual(
            config_a.with_user(self.mc_user).read(["name"])[0]["name"],
            "Intervals AFR company A",
        )
        with self.assertRaises(AccessError):
            config_b.with_user(self.mc_user).read(["name"])
