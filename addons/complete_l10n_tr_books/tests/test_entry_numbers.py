# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The journal entry number (madde no): its order, its fiscal year, its storing at lock."""

from datetime import date, datetime, timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TrBooksCase


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEntryNumbers(TrBooksCase):
    def test_numbers_follow_date_then_posting(self):
        """Entries posted out of date order are numbered by date; same date by posting."""
        march_first = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        january = self.entry(date(2025, 1, 15), self.cash, self.capital, 1000.0)
        march_second = self.entry(date(2025, 3, 10), self.bank, self.cash, 50.0)
        february = self.entry(date(2025, 2, 1), self.customers, self.sales, 300.0)
        draft = self.entry(date(2025, 1, 20), self.cash, self.sales, 10.0, post=False)
        self.assertEqual(self.numbers(january, february, march_first, march_second), [1, 2, 3, 4])
        self.assertEqual(self.numbers(draft), [0], "a draft entry has no number")
        # the posting order decides, not the record id: reposting puts an entry last
        march_first.button_draft()
        march_first.action_post()
        self.assertEqual(self.numbers(march_second, march_first), [3, 4])

    def test_numbers_start_again_each_fiscal_year(self):
        late_2024 = self.entry(date(2024, 12, 31), self.cash, self.sales, 100.0)
        early_2025 = self.entry(date(2025, 1, 1), self.cash, self.sales, 100.0)
        mid_2024 = self.entry(date(2024, 6, 1), self.cash, self.sales, 100.0)
        self.assertEqual(self.numbers(mid_2024, late_2024, early_2025), [1, 2, 1])

    def test_defined_fiscal_year(self):
        """account_fiscal_year's years win over the company's fiscal year end."""
        self.env["account.fiscal.year"].create(
            {
                "name": "FY 2023-2024",
                "date_from": date(2023, 7, 1),
                "date_to": date(2024, 6, 30),
                "company_id": self.company.id,
            }
        )
        february = self.entry(date(2024, 2, 1), self.cash, self.sales, 10.0)
        december = self.entry(date(2023, 12, 1), self.cash, self.sales, 10.0)
        july = self.entry(date(2024, 7, 5), self.cash, self.sales, 10.0)
        self.assertEqual(self.numbers(december, february, july), [1, 2, 1])

    def test_earlier_entry_renumbers_open_period(self):
        march = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        april = self.entry(date(2025, 4, 10), self.cash, self.sales, 100.0)
        self.assertEqual(self.numbers(march, april), [1, 2])
        january = self.entry(date(2025, 1, 5), self.cash, self.capital, 500.0)
        self.assertEqual(self.numbers(january, march, april), [1, 2, 3])
        self.assertFalse(march.tr_book_entry_no, "nothing is stored while the period is open")

    def test_numbers_stored_at_lock_and_kept(self):
        march = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        january = self.entry(date(2025, 1, 5), self.cash, self.capital, 500.0)
        may = self.entry(date(2025, 5, 2), self.cash, self.sales, 70.0)
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 3, 31))
        self.assertEqual([january.tr_book_entry_no, march.tr_book_entry_no], [1, 2])
        self.assertFalse(may.tr_book_entry_no, "May is after the lock date")
        # an entry of the open period dated before May moves May, not the stored ones
        april = self.entry(date(2025, 4, 3), self.cash, self.sales, 20.0)
        self.assertEqual(self.numbers(january, march, april, may), [1, 2, 3, 4])
        # lowering the lock date does not unstore the numbers
        self.company.fiscalyear_lock_date = date(2025, 1, 31)
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 3, 31))
        self.assertEqual(march.tr_book_entry_no, 2)
        # the hard lock date stores as well
        self.company.hard_lock_date = date(2025, 4, 30)
        self.assertEqual([april.tr_book_entry_no, may.tr_book_entry_no], [3, 0])
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 4, 30))

    def test_sale_lock_date_stores_nothing(self):
        """A lock date that closes only part of the journals does not freeze the books."""
        march = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        self.company.sale_lock_date = date(2025, 3, 31)
        self.assertFalse(march.tr_book_entry_no)
        self.assertFalse(self.company.tr_book_stored_until)

    def test_late_entry_in_locked_period_refused(self):
        january = self.entry(date(2025, 1, 5), self.cash, self.capital, 500.0)
        march = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        lock = date(2025, 3, 31)
        self.company.fiscalyear_lock_date = lock

        # Community: a posted entry cannot be redated into the locked period ...
        april = self.entry(date(2025, 4, 10), self.cash, self.sales, 30.0)
        with self.assertRaises(UserError):
            april.write({"date": date(2025, 2, 1)})
        # ... nor a stored entry reset to draft
        with self.assertRaises(UserError):
            march.button_draft()

        # Community 20 moves the date of a late entry out of the locked period when it posts
        late = self.entry(date(2025, 2, 20), self.cash, self.sales, 40.0, post=False)
        late.action_post()
        self.assertGreater(late.date, lock)
        self.assertGreater(late.tr_book_entry_number, 2)
        self.assertEqual([january.tr_book_entry_no, march.tr_book_entry_no], [1, 2])

        # a user with a lock date exception passes Community's check: the books refuse
        self.env["account.lock_exception"].create(
            {
                "company_id": self.company.id,
                "user_id": self.env.user.id,
                "fiscalyear_lock_date": date(2025, 1, 1),
                "end_datetime": datetime.now() + timedelta(hours=1),
                "reason": "late entry",
            }
        )
        self.company.invalidate_recordset()
        excepted = self.entry(date(2025, 2, 21), self.cash, self.sales, 15.0, post=False)
        with self.assertRaisesRegex(UserError, "numbered and stored"):
            excepted.action_post()
        with self.assertRaisesRegex(UserError, "printed in the legal books"):
            march.button_draft()
        self.assertEqual(march.state, "posted")
