# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import calendar
import datetime

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Command

STATEMENT_REPORTS = {
    "balance": "complete_l10n_tr_statements.tr_st_bs",
    "income": "complete_l10n_tr_statements.tr_st_is",
}


def year_back(day):
    """The same day one year earlier; the last day of a month stays the last day (28.02.2029
    gives 29.02.2028, 29.02.2028 gives 28.02.2027)."""
    back = day - relativedelta(years=1)
    if day.day == calendar.monthrange(day.year, day.month)[1]:
        back = back.replace(day=calendar.monthrange(back.year, back.month)[1])
    return back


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
        "to this date, beside the same span of the previous year.",
    )
    previous = fields.Selection(
        [
            ("fiscal_year_end", "End of the Previous Fiscal Year"),
            ("same_date", "Same Date One Year Earlier"),
        ],
        string="Previous Period Column",
        required=True,
        default="fiscal_year_end",
        help="Balance sheet: the previous period is the closing balance sheet of the previous "
        "fiscal year, or the balance sheet of the same date one year earlier.",
    )
    show_all_lines = fields.Boolean(
        help="Show the lines without amounts too, as the printed form of the communiqué does.",
    )
    target_move = fields.Selection(
        [("posted", "Posted Entries"), ("all", "All Entries")],
        string="Entries",
        required=True,
        default="posted",
    )

    @api.model
    def _tr_spans(self, company, statement, date_end, previous="fiscal_year_end"):
        """(date_from, date_to) of the previous and of the current period."""
        current_start = company.compute_fiscalyear_dates(date_end)["date_from"]
        if statement == "balance" and previous == "fiscal_year_end":
            previous_end = current_start - datetime.timedelta(days=1)
        else:
            previous_end = year_back(date_end)
        previous_start = company.compute_fiscalyear_dates(previous_end)["date_from"]
        return [(previous_start, previous_end), (current_start, date_end)]

    def _tr_column_label(self, label, date_from, date_to):
        lang = self.env["res.lang"]._lang_get(self.env.user.lang or "en_US")
        fmt = lang.date_format
        if self.statement == "balance":
            return f"{label} ({date_to.strftime(fmt)})"
        return f"{label} ({date_from.strftime(fmt)} - {date_to.strftime(fmt)})"

    def _tr_closing_filter(self, date_to):
        """The balance sheet is drawn up before the closing entry (kapanış kaydı) of its date.

        Closing entries are told apart by the closing type that account_fiscal_year_closing puts
        on journal entries; without that module there is nothing to leave out. A closing entry
        dated before the column's date stays: the opening entry that mirrors it follows.
        """
        if self.statement != "balance" or "closing_type" not in self.env["account.move"]._fields:
            return "[]"
        day = fields.Date.to_string(date_to)
        return repr(["|", ("move_id.closing_type", "!=", "closing"), ("date", "<", day)])

    def _tr_instance(self):
        self.ensure_one()
        if self.company_id not in self.env.companies:
            raise AccessError(
                self.env._("You may not run the statement of %s.", self.company_id.display_name)
            )
        report = self.env.ref(STATEMENT_REPORTS[self.statement])
        labels = (self.env._("Previous Period"), self.env._("Current Period"))
        spans = self._tr_spans(self.company_id, self.statement, self.date_end, self.previous)
        periods = []
        for sequence, (label, (date_from, date_to)) in enumerate(zip(labels, spans, strict=True)):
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
                    "tr_st_show_all_lines": self.show_all_lines,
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
