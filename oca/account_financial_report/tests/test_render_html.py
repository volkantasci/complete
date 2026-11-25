# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import json
from urllib.parse import urlencode

import lxml.html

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

    def test_trial_balance_html_page(self):
        """The report body sits in a ``div.page`` inside the article.

        Odoo 20 QWeb drops the attributes of a ``<t>`` element, so a
        ``<t class="page">`` renders no page element at all.
        """
        for show_partner_details, show_hierarchy in (
            (False, False),
            (False, True),
            (True, False),
        ):
            with self.subTest(
                show_partner_details=show_partner_details,
                show_hierarchy=show_hierarchy,
            ):
                html = self._render(
                    "trial.balance.report.wizard",
                    "account_financial_report.trial_balance",
                    {
                        "date_from": self.date_from,
                        "date_to": self.today,
                        "show_partner_details": show_partner_details,
                        "show_hierarchy": show_hierarchy,
                    },
                )
                tree = lxml.html.fromstring(html)
                pages = tree.xpath(
                    "//div[contains(concat(' ', normalize-space(@class), ' '),"
                    " ' article ')]/div[@class='page']"
                )
                self.assertEqual(len(pages), 1)
                self.assertIn("Trial Balance", pages[0].xpath("string(.//h4)"))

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

    def test_journal_ledger_html_partner_once(self):
        """The partner is printed on the first line of each entry and again
        only when it changes (``last_partner`` starts at None for each move:
        20.0's ``t-set`` ignores ``t-eval``).

        The fix has no visible effect: with ``t-eval`` ignored, both names
        start as an empty string. That only differs from None for a first
        line without partner, whose partner name is also an empty string:
        the old template wrote no element in the cell, the new one an empty
        span; the text is the same. ``entry_3`` covers that case.
        """
        invoice_2 = self.init_invoice(
            "out_invoice",
            partner=self.partner_a,
            invoice_date=self.today,
            post=True,
            amounts=[50],
            taxes=self.company_data["default_tax_sale"],
        )
        entry_3 = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": self.today,
                "journal_id": self.invoice.journal_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": self.company_data[
                                "default_account_revenue"
                            ].id,
                            "credit": 30.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": self.receivable.id,
                            "partner_id": self.partner_a.id,
                            "debit": 30.0,
                        },
                    ),
                ],
            }
        )
        entry_3.action_post()
        html = self._render(
            "journal.ledger.report.wizard",
            "account_financial_report.journal_ledger",
            {
                "date_from": self.date_from,
                "date_to": self.today,
                "journal_ids": [(6, 0, self.invoice.journal_id.ids)],
                "group_option": "journal",
            },
        )
        tree = lxml.html.fromstring(html)
        rows = tree.xpath(
            "//div[contains(concat(' ', normalize-space(@class), ' '), ' lines ')]"
            "[div[@name='entry']]"
        )
        entries = {}
        current = None
        for row in rows:
            entry = row.xpath("string(div[@name='entry'])").strip()
            partner = row.xpath("string(div[@name='partner'])").strip()
            if entry:
                current = entries.setdefault(entry, [])
            if current is not None:
                current.append(partner)
        for move in self.invoice | invoice_2:
            self.assertIn(move.name, entries)
            partners = entries[move.name]
            self.assertGreater(len(partners), 1)
            self.assertEqual(partners[0], self.partner_a.name)
            self.assertEqual(set(partners[1:]), {""})
        # first line without partner: nothing shown; then the partner once
        self.assertEqual(entries[entry_3.name], ["", self.partner_a.name])

    def test_vat_report_html_cells(self):
        """Each value of the VAT report (code, name, net, tax, on the group
        rows and on the tax detail rows) sits whole in one element of its
        own, the span written by the ``t-out``, inside the cell's link span
        where there is one. A ``<t t-att-style ... t-out>`` (upstream) wrote
        the value with no element of its own: 20.0's QWeb drops the
        attributes of a ``<t>``.

        Note: no ``style`` variable is set anywhere in the VAT report (nor
        upstream), so ``t-att-style`` writes no attribute, before or after
        the change; the test checks the element, not a style.
        """
        html = self._render(
            "vat.report.wizard",
            "account_financial_report.vat_report",
            {
                "date_from": self.date_from,
                "date_to": self.today,
                "based_on": "taxgroups",
                "tax_detail": True,
            },
        )
        tree = lxml.html.fromstring(html)
        rows = tree.xpath(
            "//div[contains(concat(' ', normalize-space(@class), ' '), ' lines ')]"
        )
        bold_rows = [r for r in rows if "font-weight: bold" in (r.get("style") or "")]
        detail_rows = [r for r in rows if r not in bold_rows]
        self.assertTrue(bold_rows)
        self.assertTrue(detail_rows)
        cells = [cell for row in bold_rows for cell in row.xpath("div")]
        # the detail rows start with an empty cell
        cells += [cell for row in detail_rows for cell in row.xpath("div")[1:]]
        self.assertEqual(len(cells), 4 * len(bold_rows) + 3 * len(detail_rows))
        for cell in cells:
            value = cell.text_content().strip()
            self.assertTrue(value)
            # the element of the t-out: a span with none of the link
            # attributes, not the monetary widget's inner span
            own = [
                span
                for span in cell.iter("span")
                if not {"res-id", "res-model", "domain", "view-type"} & set(span.attrib)
                and "oe_currency_value" not in (span.get("class") or "")
            ]
            self.assertEqual(len(own), 1, value)
            self.assertEqual(own[0].text_content().strip(), value)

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
