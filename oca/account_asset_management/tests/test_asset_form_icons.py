# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingHttpCommon


@tagged("post_install", "-at_install")
class TestAssetFormIcons(AccountTestInvoicingHttpCommon):
    """The asset form's button icons are drawn (Odoo 20 icon names)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        profile = cls.env["account.asset.profile"].create(
            {
                "name": "Hardware - 3 Years",
                "account_expense_depreciation_id": cls.company_data[
                    "default_account_expense"
                ].id,
                "account_asset_id": cls.company_data["default_account_assets"].id,
                "account_depreciation_id": cls.company_data[
                    "default_account_assets"
                ].id,
                "journal_id": cls.company_data["default_journal_purchase"].id,
                "method_time": "year",
                "method_number": 3,
                "method_period": "year",
            }
        )
        cls.asset = cls.env["account.asset"].create(
            {
                "name": "Laptop",
                "profile_id": profile.id,
                "purchase_value": 1500,
                "date_start": "2026-01-01",
            }
        )

    def test_asset_form_icons(self):
        self.start_tour(
            f"/odoo/action-account_asset_management.account_asset_action/{self.asset.id}",
            "account_asset_management_form_icons",
            login=self.env.user.login,
        )
