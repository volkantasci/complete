# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingHttpCommon


@tagged("post_install", "-at_install")
class TestReconcileReopen(AccountTestInvoicingHttpCommon):
    """Open the reconciliation of a bank journal twice, then reload."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank_journal = cls.env["account.journal"].create(
            {"name": "Reconcile Reopen Bank", "type": "bank", "code": "BNKRR"}
        )
        cls.env["account.bank.statement.line"].create(
            [
                {
                    "journal_id": cls.bank_journal.id,
                    "date": "2026-01-01",
                    "payment_ref": f"Line {amount}",
                    "amount": amount,
                }
                for amount in (100, 200)
            ]
        )

    def test_reconcile_reopen(self):
        self.start_tour(
            "/odoo/action-account.open_account_journal_dashboard_kanban",
            "account_reconcile_oca_reopen",
            login=self.env.user.login,
        )
