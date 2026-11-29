from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import common


class TestFiscalYearDates(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.FiscalYear = cls.env["account.fiscal.year"]

    def _close_year_on(self, day, month):
        """Set the yearly closing day of the main company."""
        self.company.write(
            {"fiscalyear_last_day": day, "fiscalyear_last_month": month}
        )

    def _assert_year_bounds(self, cases):
        """Each case is (a day, the first day, the last day) of its fiscal year,
        all as ISO strings, for the main company."""
        to_date = fields.Date.to_date
        for day, first, last in cases:
            with self.subTest(day=day):
                bounds = self.company.compute_fiscalyear_dates(to_date(day))
                self.assertEqual(
                    (bounds["date_from"], bounds["date_to"]),
                    (to_date(first), to_date(last)),
                )

    def test_calendar_year(self):
        """The year closes on 31 December: it is the calendar year."""
        self._close_year_on(31, "12")
        self._assert_year_bounds(
            [
                ("2017-12-31", "2017-01-01", "2017-12-31"),
                ("2017-01-01", "2017-01-01", "2017-12-31"),
            ]
        )

    def test_year_closing_on_29_february(self):
        """The year closes on 29 February, a day that 2015 does not have."""
        self._close_year_on(29, "2")
        self._assert_year_bounds(
            [
                ("2016-02-29", "2015-03-01", "2016-02-29"),
                ("2015-03-01", "2015-03-01", "2016-02-29"),
            ]
        )

    def test_year_closing_on_28_february(self):
        """The year closes on 28 February; in a leap year it takes the 29th."""
        self._close_year_on(28, "2")
        self._assert_year_bounds(
            [
                ("2016-02-29", "2015-03-01", "2016-02-29"),
                ("2016-03-01", "2016-03-01", "2017-02-28"),
            ]
        )

    def test_defined_years_and_gaps(self):
        """Defined fiscal years win, and the default year fills the gaps."""
        self._close_year_on(31, "12")
        first_half = {
            "name": "6 month 2017",
            "date_from": "2017-01-01",
            "date_to": "2017-05-31",
            "company_id": self.company.id,
        }
        self.FiscalYear.create(first_half)
        self._assert_year_bounds(
            [
                # a day of the defined year gives that year
                ("2017-02-01", "2017-01-01", "2017-05-31"),
                # a later day gives the rest of the calendar year
                ("2017-11-01", "2017-06-01", "2017-12-31"),
            ]
        )

        last_quarter = dict(
            first_half,
            name="last 3 month 2017",
            date_from="2017-10-01",
            date_to="2017-12-31",
        )
        self.FiscalYear.create(last_quarter)
        # a day between the two defined years gives the gap only
        self._assert_year_bounds([("2017-07-01", "2017-06-01", "2017-09-30")])

    def test_fiscal_year_dates_for_a_billing_user(self):
        """A user without the accounting groups gets the fiscal year dates too:
        Odoo 20.0 calls compute_fiscalyear_dates on its dashboard and when posting."""
        company = self.env.ref("base.main_company")
        self.env["account.fiscal.year"].create(
            {
                "name": "FY 2017 shifted",
                "date_from": "2017-02-01",
                "date_to": "2018-01-31",
                "company_id": company.id,
            }
        )
        for groups in ("account.group_account_invoice", "account.group_account_readonly"):
            user = common.new_test_user(
                self.env, login=f"fy_{groups.split('.')[1]}", groups=f"base.group_user,{groups}"
            )
            res = company.with_user(user).compute_fiscalyear_dates(
                fields.Date.from_string("2017-06-01")
            )
            self.assertEqual(res["date_from"], fields.Date.from_string("2017-02-01"))
            self.assertEqual(res["date_to"], fields.Date.from_string("2018-01-31"))

    def test_fiscal_year_record_stays_in_the_caller_environment(self):
        """The fiscal year is searched as superuser, but the caller does not get
        that superuser record: a plain internal user, who may not read fiscal
        years, gets the dates without a record; an accountant gets the record in
        their own environment; an accountant of another company, who may read
        fiscal years but not this company's (the multi-company rule hides it),
        gets the dates without a record."""
        to_date = fields.Date.to_date
        fiscal_year = self.FiscalYear.create(
            {
                "name": "FY 2017 shifted",
                "date_from": "2017-02-01",
                "date_to": "2018-01-31",
                "company_id": self.company.id,
            }
        )
        plain_user = common.new_test_user(
            self.env, login="fy_plain_user", groups="base.group_user"
        )
        accountant = common.new_test_user(
            self.env,
            login="fy_accountant",
            groups="base.group_user,account.group_account_user",
        )
        other_company = self.env["res.company"].create({"name": "FY Other Co"})
        other_accountant = common.new_test_user(
            self.env,
            login="fy_other_accountant",
            groups="base.group_user,account.group_account_user",
            company_id=other_company.id,
            company_ids=[Command.set(other_company.ids)],
        )
        self.assertTrue(
            self.FiscalYear.with_user(other_accountant).has_access("read"),
            "the other company's accountant may read fiscal years",
        )
        self.assertFalse(fiscal_year.with_user(other_accountant).has_access("read"))
        for user in (plain_user, accountant, other_accountant):
            with self.subTest(user=user.login):
                bounds = self.company.with_user(user).compute_fiscalyear_dates(
                    to_date("2017-06-01")
                )
                self.assertEqual(
                    (bounds["date_from"], bounds["date_to"]),
                    (to_date("2017-02-01"), to_date("2018-01-31")),
                )
                if user != accountant:
                    self.assertNotIn("record", bounds)
                    continue
                record = bounds["record"]
                self.assertEqual(record, fiscal_year)
                self.assertEqual(record.env.uid, user.id)
                self.assertFalse(record.env.su)

    def test_fiscal_years_of_another_company_are_hidden(self):
        """The multi-company rule: a user reads the fiscal years of their
        company and not those of a company they are not allowed in."""
        other_company = self.env["res.company"].create({"name": "FY Other Co"})
        own_year = self.FiscalYear.create(
            {
                "name": "Own 2030",
                "date_from": "2030-01-01",
                "date_to": "2030-12-31",
                "company_id": self.company.id,
            }
        )
        foreign_year = self.FiscalYear.create(
            {
                "name": "Foreign 2030",
                "date_from": "2030-01-01",
                "date_to": "2030-12-31",
                "company_id": other_company.id,
            }
        )
        user = common.new_test_user(
            self.env,
            login="fy_one_company_user",
            groups="base.group_user,account.group_account_user",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        years_as_user = self.FiscalYear.with_user(user)

        self.assertEqual(own_year.with_user(user).read(["name"])[0]["name"], "Own 2030")
        with self.assertRaises(AccessError):
            foreign_year.with_user(user).read(["name"])
        visible = years_as_user.search([("date_from", "=", "2030-01-01")])
        self.assertEqual(visible, own_year)
