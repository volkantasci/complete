# Copyright 2024 Sygel - Manuel Regidor
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

import base64
from unittest.mock import patch

from lxml import etree

import odoo.tests.common as common
from odoo.exceptions import UserError
from odoo.tools.misc import file_path


class TestAccountStatementImportFile(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur_currency = cls.env.ref("base.EUR")
        cls.eur_currency.write({"active": True})
        cls.bank_account = cls.env["res.partner.bank"].create(
            {"account_number": "1111111111", "partner_id": cls.env.company.partner_id.id}
        )
        cls.bank_account_2 = cls.env["res.partner.bank"].create(
            {"account_number": "3333333333", "partner_id": cls.env.company.partner_id.id}
        )
        cls.journal_1 = cls.env["account.journal"].create(
            {
                "name": "Test asset journal-1",
                "code": "AST-1",
                "type": "bank",
                "bank_account_id": cls.bank_account.id,
            }
        )
        cls.journal_2 = cls.env["account.journal"].create(
            {
                "name": "Test asset journal-2",
                "code": "AST-2",
                "type": "bank",
                "bank_account_id": cls.bank_account.id,
            }
        )
        f_path = file_path(
            "account_statement_import_file/tests/samples/test_statement_import.txt"
        )
        file = base64.b64encode(open(f_path, "rb").read()).decode()
        cls.import_wizard = (
            cls.env["account.statement.import"]
            .with_context(journal_id=cls.journal_1.id)
            .create({"statement_file": file, "statement_filename": "Test"})
        )

    def test_complete_stmts_vals(self):
        # ERROR: Missing payment_ref on a transaction.
        import_wizard = self.import_wizard
        stmts_vals = [{"transactions": [{"payment_ref": ""}]}]
        with self.assertRaises(UserError):
            import_wizard._complete_stmts_vals(stmts_vals, self.journal_1, "1111111111")

    def test_match_journal(self):
        import_wizard = self.import_wizard

        # ERROR: The format of this bank statement file doesn't "
        # contain the bank account number, so you must
        # start the wizard from the right bank journal
        # in the dashboard.
        with self.assertRaises(UserError):
            import_wizard.with_context(journal_id=False)._match_journal(
                False, self.eur_currency
            )

        # ERROR: The journal found for the file (%(journal_match)s) is "
        # "different from the selected journal (%(journal_selected)s).
        with self.assertRaises(UserError):
            import_wizard.with_context(journal_id=self.journal_2.id)._match_journal(
                "1111111111", self.eur_currency
            )

        # ERROR: The bank account with number '%(account_number)s' exists in Odoo
        # but it is not set on any bank journal. You should
        # set it on the related bank journal. If the related
        # bank journal doesn't exist yet, you should create
        # a new one.
        self.journal_1.write({"type": "general"})
        self.journal_2.write({"type": "general"})
        with self.assertRaises(UserError):
            import_wizard.with_context(journal_id=self.journal_2.id)._match_journal(
                "1111111111", self.eur_currency
            )

        # ERROR: Could not find any bank account with number '%(account_number)s'
        # linked to partner '%(partner_name)s'. You should create the bank
        # account and set it on the related bank journal.
        # If the related bank journal doesn't exist yet, you
        # should create a new one."
        with self.assertRaises(UserError):
            import_wizard.with_context(journal_id=self.journal_2.id)._match_journal(
                "2222222222", self.eur_currency
            )

    def test_import_statements_in_file_order(self):
        """A file with three statements gives them all, in the order of the
        file: B, C, A, which is neither their date order (C, B, A; or A, B, C
        backwards) nor their name order (A, B, C; or C, B, A backwards)."""
        currency_code = (self.journal_1.currency_id or self.env.company.currency_id).name

        def statement(name, day, unique_id):
            return {
                "name": name,
                "date": day,
                "transactions": [
                    {
                        "payment_ref": f"Payment {name}",
                        "date": day,
                        "amount": 10.0,
                        "unique_import_id": unique_id,
                    }
                ],
            }

        parsed = (
            currency_code,
            "1111111111",
            [
                statement("File-order B", "2026-02-28", "file-order-b-1"),
                statement("File-order C", "2026-01-31", "file-order-c-1"),
                statement("File-order A", "2026-03-31", "file-order-a-1"),
            ],
        )
        Wizard = type(self.env["account.statement.import"])
        with patch.object(Wizard, "_parse_file", autospec=True, return_value=parsed):
            result = self.import_wizard._import_file()
        statements = self.env["account.bank.statement"].browse(result["statement_ids"])
        self.assertEqual(
            statements.mapped("name"), ["File-order B", "File-order C", "File-order A"]
        )
        # neither the date order nor the name order, either way
        self.assertNotIn(
            statements.ids,
            [
                statements.sorted("date").ids,
                statements.sorted("date", reverse=True).ids,
                statements.sorted("name").ids,
                statements.sorted("name", reverse=True).ids,
            ],
        )
        self.assertEqual(statements.journal_id, self.journal_1)

    def test_journal_dashboard_import_button_groups(self):
        """The dashboard's import button and link are for full accounting
        users: the view of the journal dashboard leaves them out for a user
        without account.group_account_user."""
        view = self.env.ref("account.account_journal_dashboard_kanban_view")
        billing_user = common.new_test_user(
            self.env,
            login="import_file_billing",
            groups="base.group_user,account.group_account_invoice",
        )
        accountant = common.new_test_user(
            self.env,
            login="import_file_accountant",
            groups="base.group_user,account.group_account_user",
        )
        for user, expected in ((billing_user, 0), (accountant, 1)):
            with self.subTest(user=user.login):
                views = (
                    self.env["account.journal"]
                    .with_user(user)
                    .get_views([(view.id, "kanban")])
                )
                arch = etree.fromstring(views["views"]["kanban"]["arch"])
                buttons = arch.xpath("//button[@name='import_account_statement']")
                links = arch.xpath("//a[@name='import_account_statement']")
                self.assertEqual(len(buttons), expected)
                self.assertEqual(len(links), expected)

    def test_import_single_statement(self):
        import_wizard = self.import_wizard
        # ERROR: The parsing of the statement file returned an invalid result.
        vals = [1, 1, {"val1: 1"}]
        result = {"statement_ids": [], "notifications": []}
        with self.assertRaises(UserError):
            import_wizard.import_single_statement(vals, result)

        # ERROR: Missing currency code in the bank statement file.
        vals = (
            False,
            "2910907154",
            [
                {
                    "transactions": [
                        {
                            "payment_ref": "PAYMENT REF",
                            "ref": "REF",
                            "amount": -1,
                            "partner_name": "PARTNER",
                        },
                    ],
                    "balance_start": 10,
                    "balance_end_real": 9,
                }
            ],
        )
        with self.assertRaises(UserError):
            import_wizard.import_single_statement(vals, result)

        # ERROR: The bank statement file uses currency '%s' but there is no
        # such currency in Odoo."
        vals = (
            "NOK",
            "2910907154",
            [
                {
                    "transactions": [
                        {
                            "payment_ref": "PAYMENT REF",
                            "ref": "REF",
                            "amount": -1,
                            "partner_name": "PARTNER",
                        },
                    ],
                    "balance_start": 10,
                    "balance_end_real": 9,
                }
            ],
        )
        with self.assertRaises(UserError):
            import_wizard.import_single_statement(vals, result)
