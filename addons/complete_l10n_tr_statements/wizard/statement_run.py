# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.fields import Command

STATEMENT_REPORTS = {
    "balance": "complete_l10n_tr_statements.tr_st_bs",
    "income": "complete_l10n_tr_statements.tr_st_is",
}


class TrStatementRun(models.TransientModel):
    """Opens the detailed balance sheet or income statement of the MSUGT for an end date.

    Each run makes a temporary mis_builder report instance with two fixed columns, the previous
    period and the current period, in the communiqué's order.
    """

    _name = "complete.tr.statement.run"
    _description = "Financial Statement of Türkiye"

    statement = fields.Selection(
        [("balance", "Balance Sheet"), ("income", "Income Statement")],
        required=True,
        default="balance",
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        domain=lambda self: [("id", "in", self.env.companies.ids)],
    )
    date_end = fields.Date(
        string="End Date",
        required=True,
        default=fields.Date.context_today,
        help="Balance sheet: the balances up to this date. Income statement: the fiscal year up "
        "to this date. The previous period column is the same span one year earlier.",
    )
    target_move = fields.Selection(
        [("posted", "Posted Entries"), ("all", "All Entries")],
        string="Entries",
        required=True,
        default="posted",
    )

    @api.model
    def _tr_spans(self, company, statement, date_end):
        """(date_from, date_to) of the previous and of the current period."""
        spans = []
        for years_back in (1, 0):
            end = date_end - relativedelta(years=years_back)
            start = company.compute_fiscalyear_dates(end)["date_from"]
            spans.append((start, end))
        return spans

    def _tr_column_label(self, label, date_from, date_to):
        lang = self.env["res.lang"]._lang_get(self.env.user.lang or "en_US")
        fmt = lang.date_format
        if self.statement == "balance":
            return f"{label} ({date_to.strftime(fmt)})"
        return f"{label} ({date_from.strftime(fmt)} - {date_to.strftime(fmt)})"

    def _tr_closing_filter(self, date_to):
        """The balance sheet is drawn up before the closing entry (kapanış kaydı) of its date.

        Closing entries are told apart by the closing type that account_fiscal_year_closing puts
        on journal entries; without that module there is nothing to leave out.
        """
        if self.statement != "balance" or "closing_type" not in self.env["account.move"]._fields:
            return "[]"
        day = fields.Date.to_string(date_to)
        return repr(["|", ("move_id.closing_type", "!=", "closing"), ("date", "<", day)])

    def _tr_instance(self):
        self.ensure_one()
        report = self.env.ref(STATEMENT_REPORTS[self.statement])
        labels = (self.env._("Previous Period"), self.env._("Current Period"))
        periods = []
        for sequence, (label, (date_from, date_to)) in enumerate(
            zip(labels, self._tr_spans(self.company_id, self.statement, self.date_end), strict=True)
        ):
            periods.append(
                Command.create(
                    {
                        "name": self._tr_column_label(label, date_from, date_to),
                        "mode": "fix",
                        "manual_date_from": date_from,
                        "manual_date_to": date_to,
                        "sequence": sequence,
                        "analytic_domain": self._tr_closing_filter(date_to),
                    }
                )
            )
        # report instances are for accounting managers; the statement is for every accounting
        # user who may read the journal items, so the temporary instance is made as superuser
        instance = (
            self.env["mis.report.instance"]
            .sudo()
            .create(
                {
                    "name": f"{report.name} - {self.company_id.name}",
                    "report_id": report.id,
                    "company_id": self.company_id.id,
                    "target_move": self.target_move,
                    "temporary": True,
                    "display_columns_description": False,
                    "period_ids": periods,
                }
            )
        )
        return instance.sudo(False)

    def action_show(self):
        return self._tr_instance().preview()

    def action_pdf(self):
        return self._tr_instance().print_pdf()

    def action_xlsx(self):
        return self._tr_instance().export_xls()
