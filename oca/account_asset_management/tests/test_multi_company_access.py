# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestMultiCompanyAccess(AccountTestInvoicingCommon):
    """The multi-company rows of ir.access.csv (record rules up to 19.0)
    keep an accountant of one company away from the asset groups and
    profiles of another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_data_b = cls.setup_other_company(name="Assets B")
        cls.mc_user = new_test_user(
            cls.env,
            login="asset_mc_user",
            groups="base.group_user,account.group_account_user",
            company_id=cls.company_data["company"].id,
            company_ids=[Command.set(cls.company_data["company"].ids)],
        )

    def _assert_own_company_only(self, record_a, record_b):
        as_user = record_a.with_user(self.mc_user)
        self.assertEqual(
            as_user.search([("id", "in", (record_a | record_b).ids)]), as_user
        )
        self.assertEqual(
            as_user.read(["company_id"])[0]["company_id"][0],
            self.company_data["company"].id,
        )
        with self.assertRaises(AccessError):
            record_b.with_user(self.mc_user).read(["company_id"])

    def test_asset_group(self):
        group_a, group_b = (
            self.env["account.asset.group"].create(
                {"name": f"Group {data['company'].name}", "company_id": data["company"].id}
            )
            for data in (self.company_data, self.company_data_b)
        )
        self._assert_own_company_only(group_a, group_b)

    def test_asset_profile(self):
        profile_a, profile_b = (
            # The profile sets the company-dependent asset_profile_id of its
            # asset account: create it in its own company.
            self.env["account.asset.profile"]
            .with_company(data["company"])
            .create(
                {
                    "name": f"Profile {data['company'].name}",
                    "company_id": data["company"].id,
                    "account_asset_id": data["default_account_assets"].id,
                    "account_depreciation_id": data["default_account_assets"].id,
                    "account_expense_depreciation_id": data[
                        "default_account_expense"
                    ].id,
                    "journal_id": data["default_journal_misc"].id,
                }
            )
            for data in (self.company_data, self.company_data_b)
        )
        self._assert_own_company_only(profile_a, profile_b)
