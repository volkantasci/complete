# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingHttpCommon


@tagged("post_install", "-at_install")
class TestGeneralLedgerHtmlTour(AccountTestInvoicingHttpCommon):
    """The general ledger's HTML page in the backend, in a browser.

    The tour opens the wizard, views the report (button_export_html), clicks
    Export, an account, an initial balance amount and a line amount.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The 20.0 generic chart has two "Current Year Earnings" accounts
        # (999999 and 999998, "Accumulated Retained Earnings"); the wizard
        # only opens the report when the company has one.
        cls.env["account.account"].search(
            [
                ("account_type", "=", "equity_unaffected"),
                ("company_ids", "in", cls.env.company.ids),
                ("code", "=", "999998"),
            ]
        ).account_type = "equity"
        # Skip the document layout configurator shown before a first report.
        cls.env.company.external_report_layout_id = cls.env.ref(
            "web.external_layout_standard"
        )
        today = fields.Date.today()
        # Before the report's period: the partner's initial balance.
        cls.init_invoice(
            "out_invoice",
            partner=cls.partner_a,
            invoice_date=today.replace(year=today.year - 1, month=6, day=1),
            post=True,
            amounts=[100],
        )
        # In the report's period: a line.
        cls.init_invoice(
            "out_invoice",
            partner=cls.partner_a,
            invoice_date=today,
            post=True,
            amounts=[200],
        )

    def test_general_ledger_html_tour(self):
        # The tour checks that the browser receives an .xlsx file; this checks
        # that the server answered it with the general ledger's XLSX report.
        report_model = self.registry["ir.actions.report"]
        render_xlsx = report_model._render_xlsx
        rendered = []

        def _render_xlsx(report, report_ref, docids, data):
            result = render_xlsx(report, report_ref, docids, data)
            rendered.append((report_ref, result))
            return result

        with patch.object(report_model, "_render_xlsx", _render_xlsx):
            self.start_tour(
                "/odoo/action-account_financial_report.action_general_ledger_wizard",
                "account_financial_report_general_ledger_html",
                login=self.env.user.login,
            )
        self.assertEqual(len(rendered), 1)
        report_ref, (content, report_type) = rendered[0]
        self.assertEqual(report_ref, "a_f_r.report_general_ledger_xlsx")
        self.assertEqual(report_type, "xlsx")
        # An XLSX file is a zip archive.
        self.assertTrue(content.startswith(b"PK\x03\x04"))
