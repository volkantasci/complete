# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import json
from urllib.parse import urlencode

from odoo import fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingHttpCommon


@tagged("post_install", "-at_install")
class TestRenderHtml(AccountTestInvoicingHttpCommon):
    """Render the qweb-html version of every report.

    Odoo 20 QWeb no longer passes the ``t-set`` of a ``t-call`` body to the
    called template, so a template that relies on it fails at rendering time.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.date_from = cls.today.replace(month=1, day=1)
        cls.partner_a.user_id = cls.env.user
        cls.invoice = cls.init_invoice(
            "out_invoice",
            partner=cls.partner_a,
            invoice_date=cls.today,
            post=True,
            amounts=[100],
            taxes=cls.company_data["default_tax_sale"],
        )
        cls.receivable = cls.company_data["default_account_receivable"]

    def _render(self, model, report_name, vals):
        """Open the report like the HTML button: GET /report/html/..."""
        wizard = self.env[model].create(vals)
        action = wizard.with_context(discard_logo_check=True).button_export_html()
        self.assertEqual(action["report_name"], report_name)
        self.authenticate(self.env.user.login, self.env.user.login)
        response = self.url_open(
            f"/report/html/{report_name}/{wizard.id}?"
            + urlencode({"options": json.dumps(action["data"], default=str)})
        )
        self.assertEqual(response.status_code, 200, response.text[-2000:])
        return response.content

    def test_general_ledger_html(self):
        for grouped_by in ("partners", "none", "taxes"):
            with self.subTest(grouped_by=grouped_by):
                html = self._render(
                    "general.ledger.report.wizard",
                    "account_financial_report.general_ledger",
                    {
                        "date_from": self.date_from,
                        "date_to": self.today,
                        "grouped_by": grouped_by,
                        "account_ids": [(6, 0, self.receivable.ids)],
                    },
                )
                self.assertIn(self.receivable.code.encode(), html)

    def test_trial_balance_html(self):
        for show_partner_details, show_hierarchy in (
            (False, False),
            (False, True),
            (True, False),
        ):
            with self.subTest(
                show_partner_details=show_partner_details,
                show_hierarchy=show_hierarchy,
            ):
                self._render(
                    "trial.balance.report.wizard",
                    "account_financial_report.trial_balance",
                    {
                        "date_from": self.date_from,
                        "date_to": self.today,
                        "show_partner_details": show_partner_details,
                        "show_hierarchy": show_hierarchy,
                    },
                )

    def test_open_items_html(self):
        for grouped_by, show_partner_details in (
            ("partners", True),
            ("partners", False),
            ("salesperson", True),
        ):
            with self.subTest(
                grouped_by=grouped_by, show_partner_details=show_partner_details
            ):
                html = self._render(
                    "open.items.report.wizard",
                    "account_financial_report.open_items",
                    {
                        "date_at": self.today,
                        "account_ids": [(6, 0, self.receivable.ids)],
                        "grouped_by": grouped_by,
                        "show_partner_details": show_partner_details,
                    },
                )
                self.assertIn(self.receivable.code.encode(), html)

    def test_aged_partner_balance_html(self):
        for show_move_line_details in (False, True):
            with self.subTest(show_move_line_details=show_move_line_details):
                html = self._render(
                    "aged.partner.balance.report.wizard",
                    "account_financial_report.aged_partner_balance",
                    {
                        "date_at": self.today,
                        "account_ids": [(6, 0, self.receivable.ids)],
                        "show_move_line_details": show_move_line_details,
                    },
                )
                self.assertIn(self.receivable.code.encode(), html)

    def test_journal_ledger_html(self):
        for group_option in ("journal", "none"):
            with self.subTest(group_option=group_option):
                self._render(
                    "journal.ledger.report.wizard",
                    "account_financial_report.journal_ledger",
                    {
                        "date_from": self.date_from,
                        "date_to": self.today,
                        "journal_ids": [(6, 0, self.invoice.journal_id.ids)],
                        "group_option": group_option,
                    },
                )

    def test_vat_report_html(self):
        for based_on in ("taxtags", "taxgroups"):
            with self.subTest(based_on=based_on):
                self._render(
                    "vat.report.wizard",
                    "account_financial_report.vat_report",
                    {
                        "date_from": self.date_from,
                        "date_to": self.today,
                        "based_on": based_on,
                        "tax_detail": True,
                    },
                )
