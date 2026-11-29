# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The legal entity (branches), the install hook, the protected fields, and the entries that
Community makes by itself around a locked period."""

from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from ..hooks import post_init_hook
from .common import TrBooksCase


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEntityAndGuards(TrBooksCase):
    def branch(self):
        branch = self.env["res.company"].create(
            {"name": "Branch İzmir", "parent_id": self.company.id}
        )
        self.env.user.company_ids |= branch
        return branch

    def branch_entry(self, branch, day, amount, post=True):
        move = (
            self.env["account.move"]
            .with_company(branch)
            .create(
                {
                    "move_type": "entry",
                    "date": day,
                    "journal_id": self.misc.id,
                    "company_id": branch.id,
                    "line_ids": [
                        Command.create({"account_id": self.cash.id, "debit": amount}),
                        Command.create({"account_id": self.sales.id, "credit": amount}),
                    ],
                }
            )
        )
        if post:
            move.action_post()
        return move

    def test_branch_entries_in_the_legal_entity_book(self):
        branch = self.branch()
        root_march = self.entry(date(2025, 3, 1), self.cash, self.sales, 100.0)
        branch_feb = self.branch_entry(branch, date(2025, 2, 1), 40.0)
        self.assertEqual(branch_feb.company_id, branch)
        self.assertEqual(self.numbers(branch_feb, root_march), [1, 2])
        # the books of the branch are those of the root company
        book = self.wizard("journal", company_id=branch.id)._tr_journal_data()
        self.assertEqual(book["company"], self.company.display_name)
        self.assertEqual([e["move_id"] for e in book["entries"]], [branch_feb.id, root_march.id])
        # the root's lock date stores the branch's entries too, and refuses them afterwards
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        self.assertEqual(branch_feb.tr_book_entry_no, 1)
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 3, 31))
        # even with a lock date exception that lets Community through
        self.env["account.lock_exception"].create(
            {
                "company_id": self.company.id,
                "user_id": self.env.user.id,
                "fiscalyear_lock_date": date(2025, 1, 1),
                "end_datetime": datetime.now() + timedelta(hours=1),
                "reason": "late branch entry",
            }
        )
        self.env.invalidate_all()
        late = self.branch_entry(branch, date(2025, 3, 2), 5.0, post=False)
        with self.assertRaisesRegex(UserError, "numbered and stored"):
            late.action_post()

    def test_install_hook_numbers_entries_and_stores_locked_companies(self):
        first = self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        second = self.entry(date(2025, 1, 10), self.cash, self.sales, 20.0)
        later = self.entry(date(2025, 6, 1), self.cash, self.sales, 30.0)
        self.env.flush_all()
        # as before the install: no posting order, a lock date already set, nothing stored
        self.env.cr.execute(
            "UPDATE account_move SET tr_book_posting_seq = NULL WHERE id = ANY(%s)",
            [[first.id, second.id, later.id]],
        )
        self.env.cr.execute(
            "UPDATE res_company SET fiscalyear_lock_date = %s WHERE id = %s",
            [date(2025, 3, 31), self.company.id],
        )
        self.env.invalidate_all()
        post_init_hook(self.env)
        self.assertLess(first.tr_book_posting_seq, second.tr_book_posting_seq)
        self.assertEqual([first.tr_book_entry_no, second.tr_book_entry_no], [1, 2])
        self.assertFalse(later.tr_book_entry_no)
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 3, 31))
        self.assertEqual(self.numbers(later), [3])

    def test_stored_fields_are_protected(self):
        move = self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        with self.assertRaisesRegex(UserError, "set by the books"):
            move.write({"tr_book_entry_no": 7})
        with self.assertRaisesRegex(UserError, "set by the books"):
            move.write({"tr_book_posting_seq": 1})
        with self.assertRaisesRegex(UserError, "cannot be changed"):
            self.company.write({"tr_book_stored_until": date(2025, 12, 31)})
        with self.assertRaisesRegex(UserError, "set by the books"):
            self.env["account.move"].create(
                {"move_type": "entry", "journal_id": self.misc.id, "tr_book_entry_no": 1}
            )

    def test_entry_created_posted(self):
        """Community refuses to create an entry already posted; should a module do it, the
        books' creation step gives it a place and checks the stored period."""
        values = {
            "move_type": "entry",
            "journal_id": self.misc.id,
            "state": "posted",
            "line_ids": [
                Command.create({"account_id": self.cash.id, "debit": 5.0}),
                Command.create({"account_id": self.sales.id, "credit": 5.0}),
            ],
        }
        with self.assertRaises(UserError):
            self.env["account.move"].create({**values, "date": date(2025, 2, 3)})
        self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        self.company.fiscalyear_lock_date = date(2025, 1, 31)

        def created_posted(day):
            # as a module creating it posted would leave it: posted, no place yet
            move = self.entry(day, self.cash, self.sales, 5.0, post=False)
            self.env.flush_all()
            self.env.cr.execute("UPDATE account_move SET state = 'posted' WHERE id = %s", [move.id])
            self.env.cr.execute(
                "UPDATE account_move_line SET parent_state = 'posted' WHERE move_id = %s",
                [move.id],
            )
            self.env.invalidate_all()
            return move

        open_move = created_posted(date(2025, 2, 3))
        self.assertFalse(open_move.tr_book_posting_seq)
        open_move._tr_book_after_create()
        self.assertTrue(open_move.tr_book_posting_seq)
        self.assertEqual(self.numbers(open_move), [2])
        with self.assertRaisesRegex(UserError, "numbered and stored"):
            created_posted(date(2025, 1, 20))._tr_book_after_create()

    def test_reset_to_draft_leaves_the_posting_order(self):
        move = self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        self.assertTrue(move.tr_book_posting_seq)
        move.button_draft()
        self.assertFalse(move.tr_book_posting_seq)

    def test_fiscal_year_over_a_stored_period_refused(self):
        self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        years = self.env["account.fiscal.year"]
        # the calendar year the company already used: allowed, the books do not change
        calendar = years.create(
            {
                "name": "2025",
                "date_from": date(2025, 1, 1),
                "date_to": date(2025, 12, 31),
                "company_id": self.company.id,
            }
        )
        calendar.name = "FY 2025"
        calendar.unlink()
        with self.assertRaisesRegex(ValidationError, "change their numbering"):
            years.create(
                {
                    "name": "Special 2025",
                    "date_from": date(2025, 2, 1),
                    "date_to": date(2026, 1, 31),
                    "company_id": self.company.id,
                }
            )
        later = years.create(
            {
                "name": "2026",
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 12, 31),
                "company_id": self.company.id,
            }
        )
        with self.assertRaisesRegex(ValidationError, "change their numbering"):
            later.date_from = date(2025, 3, 1)

    def test_lock_far_in_the_future(self):
        """A lock date years ahead stores in one round per year with entries."""
        first = self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        second = self.entry(date(2026, 5, 10), self.cash, self.sales, 10.0)
        rounds = []
        original = type(self.company)._tr_book_fiscal_year

        def counted(company, day):
            rounds.append(day)
            return original(company, day)

        with patch.object(type(self.company), "_tr_book_fiscal_year", counted):
            self.company.fiscalyear_lock_date = date(2999, 12, 31)
        self.assertEqual([first.tr_book_entry_no, second.tr_book_entry_no], [1, 1])
        self.assertEqual(self.company.tr_book_stored_until, date(2999, 12, 31))
        self.assertLessEqual(len(rounds), 4)

    def test_reversal_of_a_locked_entry_goes_to_the_open_period(self):
        march = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        lock = date(2025, 3, 31)
        self.company.fiscalyear_lock_date = lock
        reversal = march._reverse_moves([{"date": date(2025, 3, 15), "ref": "Reversal"}])
        reversal.action_post()
        self.assertGreater(reversal.date, lock)
        self.assertEqual(march.tr_book_entry_no, 1)
        self.assertEqual(self.numbers(reversal), [2])

    def test_exchange_difference_after_storing(self):
        usd = self.setup_other_currency("USD", rates=[("2020-01-01", 1 / 3)])
        partner = self.partner_a
        invoice = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date(2025, 2, 1),
                "journal_id": self.misc.id,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.customers.id,
                            "partner_id": partner.id,
                            "currency_id": usd.id,
                            "amount_currency": 100.0,
                            "debit": 300.0,
                        }
                    ),
                    Command.create({"account_id": self.sales.id, "credit": 300.0}),
                ],
            }
        )
        invoice.action_post()
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        payment = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date(2025, 4, 15),
                "journal_id": self.misc.id,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.customers.id,
                            "partner_id": partner.id,
                            "currency_id": usd.id,
                            "amount_currency": -100.0,
                            "credit": 320.0,
                        }
                    ),
                    Command.create({"account_id": self.bank.id, "debit": 320.0}),
                ],
            }
        )
        payment.action_post()
        lines = (invoice + payment).line_ids.filtered(lambda ln: ln.account_id == self.customers)
        lines.reconcile()
        exchange = (lines.matched_debit_ids | lines.matched_credit_ids).exchange_move_id
        self.assertTrue(exchange)
        self.assertEqual(exchange.state, "posted")
        self.assertGreater(exchange.date, date(2025, 3, 31))
        self.assertEqual(invoice.tr_book_entry_no, 1)
        self.assertEqual(sorted(self.numbers(payment, exchange)), [2, 3])
        book = self.wizard("journal")._tr_journal_data()
        self.assertAlmostEqual(book["debit"], book["credit"])

    def test_bank_write_off_after_storing(self):
        self.entry(date(2025, 1, 10), self.cash, self.sales, 10.0)
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        bank_journal = self.company_data["default_journal_bank"]
        st_line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": bank_journal.id,
                "date": date(2025, 4, 20),
                "amount": -25.0,
                "payment_ref": "Bank fee",
            }
        )
        move = st_line.move_id
        self.assertEqual(move.state, "posted")
        self.assertEqual(self.numbers(move), [2])
        # writing it off: the entry is reset, its suspense line goes to an expense, reposted
        expense = self.env["account.chart.template"].with_company(self.company).ref("tr770")
        move.button_draft()
        suspense = move.line_ids.filtered(
            lambda ln: ln.account_id == bank_journal.suspense_account_id
        )
        suspense.account_id = expense
        move.action_post()
        self.assertEqual(self.numbers(move), [2])
        book = self.wizard("trial")._tr_trial_data()
        self.assertAlmostEqual(book["totals"]["debit"], book["totals"]["credit"])
        self.assertIn(expense.code, [row["code"] for row in book["rows"]])
