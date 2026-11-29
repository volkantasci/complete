#  License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from datetime import timedelta

from odoo import fields, models
from odoo.tools import date_utils


class ResCompany(models.Model):
    _inherit = "res.company"

    fiscal_year_date_from = fields.Date(
        string="Start Date of the Fiscal Year",
        compute="_compute_current_fiscal_year_bounds",
        compute_sudo=True,
    )

    fiscal_year_date_to = fields.Date(
        string="End Date of the Fiscal Year",
        compute="_compute_current_fiscal_year_bounds",
        compute_sudo=True,
    )

    def _compute_current_fiscal_year_bounds(self):
        today = fields.Date.today()
        for company in self:
            bounds = company.compute_fiscalyear_dates(today)
            company.fiscal_year_date_from = bounds["date_from"]
            company.fiscal_year_date_to = bounds["date_to"]

    def compute_fiscalyear_dates(self, current_date):
        """Give the first and the last day of the fiscal year holding a day.

        :param current_date: the day to place, as a ``date`` or a ``datetime``.
        :return: a dict with ``date_from`` and ``date_to``; it also holds the
            ``record`` key when an account.fiscal.year covers that day and the
            caller may read it. The record is in the caller's environment.
        """
        self.ensure_one()

        # Core 20.0 calls this method for every user (the Invoicing dashboard, posting):
        # reading the fiscal year must not need the accounting groups.
        fiscal_years = self.env["account.fiscal.year"].sudo()

        def year_covering(day):
            return fiscal_years._get_fiscal_year(self, day, day)

        # A fiscal year defined for the company wins over the yearly closing date.
        explicit = year_covering(current_date)
        if explicit:
            bounds = {"date_from": explicit.date_from, "date_to": explicit.date_to}
            # The dates are for everyone; the record only for a caller who may
            # read it, and never as the superuser record searched above.
            record = explicit.with_env(self.env)
            if record.has_access("read"):
                bounds["record"] = record
            return bounds

        start, end = date_utils.get_fiscal_year(
            current_date,
            day=self.fiscalyear_last_day,
            month=int(self.fiscalyear_last_month),
        )

        # The year given by the closing date may run into defined fiscal years;
        # it then stops where they stop. It happens when the defined years leave
        # a hole, e.g. 2017-01-01 to 2017-02-01 and 2017-03-01 to 2017-12-31:
        # the default year of a day in that hole is 2017-02-02 to 2017-02-28.
        one_day = timedelta(days=1)
        year_at_start = year_covering(start)
        if year_at_start:
            start = year_at_start.date_to + one_day
        year_at_end = year_covering(end)
        if year_at_end:
            end = year_at_end.date_from - one_day

        return {"date_from": start, "date_to": end}
