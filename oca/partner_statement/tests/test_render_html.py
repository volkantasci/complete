# Copyright 2026 Complete contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestRenderHtml(AccountTestInvoicingCommon):
    """Render the QWeb HTML of every statement once.

    Odoo 20 QWeb no longer passes the ``t-set`` of a ``t-call`` body to the
    called template; the other tests only compute the report values.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.external_report_layout_id = cls.env.ref(
            "web.external_layout_standard"
        )
        cls.partner_a.vat = "BE0477472701"
        today = fields.Date.today()
        cls.init_invoice(
            "out_invoice",
            partner=cls.partner_a,
            invoice_date=today.replace(day=1),
            post=True,
            amounts=[1234.5],
        )

    def _render(self, wizard_model, report_name):
        wizard = (
            self.env[wizard_model]
            .with_context(active_ids=self.partner_a.ids)
            .create({"show_aging_buckets": True})
        )
        data = wizard._prepare_statement()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            report_name, self.partner_a.ids, data
        )
        html = html.decode()
        self.assertIn(self.partner_a.name, html)
        self.assertIn("1,234.50", html)
        self.assertIn("BE0477472701", html)
        return html

    def test_activity_statement_html(self):
        self._render("activity.statement.wizard", "partner_statement.activity_statement")

    def test_outstanding_statement_html(self):
        self._render(
            "outstanding.statement.wizard", "partner_statement.outstanding_statement"
        )

    def test_detailed_activity_statement_html(self):
        self._render(
            "detailed.activity.statement.wizard",
            "partner_statement.detailed_activity_statement",
        )
