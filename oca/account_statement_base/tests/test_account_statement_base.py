from lxml import etree

from odoo import Command
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestOpenEntries(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.acc_bank_stmt_model = cls.env["account.bank.statement"]
        cls.account_move_model = cls.env["account.move"]
        cls.account_move_line_model = cls.env["account.move.line"]
        cls.current_assets_account = cls.env["account.account"].search(
            [
                ("account_type", "=", "asset_current"),
                ("company_ids", "in", cls.company.ids),
            ],
            limit=1,
        )
        cls.current_assets_account.reconcile = True
        cls.non_current_assets_account = cls.env["account.account"].search(
            [
                ("account_type", "=", "asset_non_current"),
                ("company_ids", "in", cls.company.ids),
            ],
            limit=1,
        )
        cls.non_current_assets_account.reconcile = True

    def test_01_test_open_entries(self):
        move = self.account_move_model.create(
            {
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.current_assets_account.id,
                            "name": "DEMO",
                            "credit": 100,
                        }
                    ),
                    Command.create(
                        {
                            "account_id": self.non_current_assets_account.id,
                            "name": "DEMO",
                            "debit": 100,
                        }
                    ),
                ]
            }
        )
        move.action_post()
        statement = self.acc_bank_stmt_model.create(
            {
                "name": "Test Bank Statement",
                "line_ids": [
                    Command.create(
                        {
                            "date": "2024-01-01",
                            "amount": 100.0,
                            "payment_ref": move.name,
                            "line_ids": [Command.set([move.line_ids[0].id])],
                        }
                    ),
                    Command.create(
                        {
                            "date": "2024-01-01",
                            "amount": 100.0,
                            "payment_ref": move.name,
                            "line_ids": [Command.set([move.line_ids[1].id])],
                        }
                    ),
                ],
            }
        )
        domain = [
            "&",
            ("parent_state", "=", "posted"),
            ("statement_id", "=", statement.id),
        ]
        result = statement.open_entries()
        move_lines = self.env[result["res_model"]].search(result["domain"])
        self.assertTrue(result)
        self.assertEqual(result.get("res_model"), "account.move.line")
        self.assertEqual(result.get("context").get("search_default_group_by_move"), 1)
        self.assertEqual(result.get("context").get("expand"), 1)
        self.assertEqual(result.get("domain"), domain)
        self.assertIn(statement.line_ids.line_ids[0], move_lines)
        self.assertIn(statement.line_ids.line_ids[1], move_lines)

    def test_02_to_check_filter(self):
        """The "To check" filter finds the lines that are to be reviewed.

        Upstream (19.0) filtered on ``checked = False``. 20.0 replaced the
        flag by ``account.move.review_state``; Community counts an entry as
        still to check when it is "todo" or "anomaly" (journal dashboard,
        ``_compute_residual``), and as checked otherwise ("no_review",
        "reviewed", "supervised").
        """
        arch = self.env.ref(
            "account_statement_base.account_bank_statement_line_search"
        ).arch
        tree = etree.fromstring(arch)
        domain = safe_eval(tree.xpath("//filter[@name='to_check']")[0].get("domain"))
        statement = self.acc_bank_stmt_model.create(
            {
                "name": "To check statement",
                "journal_id": self.company_data["default_journal_bank"].id,
                "line_ids": [
                    Command.create(
                        {"date": "2024-01-01", "amount": 10.0 * i, "payment_ref": s}
                    )
                    for i, s in enumerate(
                        ("no_review", "todo", "reviewed", "supervised", "anomaly"),
                        start=1,
                    )
                ],
            }
        )
        lines = statement.line_ids
        for line in lines:
            self.assertEqual(line.review_state, "no_review")
            line.move_id.review_state = line.payment_ref
        found = self.env["account.bank.statement.line"].search(
            domain + [("statement_id", "=", statement.id)]
        )
        self.assertEqual(
            sorted(found.mapped("payment_ref")), ["anomaly", "todo"]
        )
