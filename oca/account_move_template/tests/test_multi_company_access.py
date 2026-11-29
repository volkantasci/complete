# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(AccountTestInvoicingCommon):
    """The multi-company row of ir.access.csv (a record rule up to 19.0)
    keeps an accountant of one company away from the entry templates of
    another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_data_b = cls.setup_other_company(name="Templates B")
        cls.mc_user = new_test_user(
            cls.env,
            login="move_template_mc_user",
            groups="base.group_user,account.group_account_user",
            company_id=cls.company_data["company"].id,
            company_ids=[Command.set(cls.company_data["company"].ids)],
        )

    def test_move_template(self):
        template_a, template_b = (
            self.env["account.move.template"].create(
                {
                    "name": f"Template {data['company'].name}",
                    "company_id": data["company"].id,
                    "journal_id": data["default_journal_misc"].id,
                }
            )
            for data in (self.company_data, self.company_data_b)
        )
        as_user = template_a.with_user(self.mc_user)
        self.assertEqual(
            as_user.search([("id", "in", (template_a | template_b).ids)]), as_user
        )
        self.assertEqual(
            as_user.read(["company_id"])[0]["company_id"][0],
            self.company_data["company"].id,
        )
        with self.assertRaises(AccessError):
            template_b.with_user(self.mc_user).read(["company_id"])
