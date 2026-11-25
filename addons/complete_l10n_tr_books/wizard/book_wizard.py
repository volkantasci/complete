# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard of the legal books and the data each book shows."""

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import ValidationError

BOOK_REPORTS = {
    "journal": "complete_l10n_tr_books.report_journal_book",
    "ledger": "complete_l10n_tr_books.report_ledger_book",
    "trial": "complete_l10n_tr_books.report_trial_book",
}
XLSX_REPORT = "complete_l10n_tr_books.report_book_xlsx"
NO_ACCOUNTING = ("line_section", "line_note", "line_subsection")


class CompleteTrBookWizard(models.TransientModel):
    _name = "complete.tr.book.wizard"
    _description = "Turkish Legal Books"
    # company, label length and the View / PDF / XLSX buttons of the OCA reports
    _inherit = "account_financial_report_abstract_wizard"

    book = fields.Selection(
        selection=[
            ("journal", "Journal (Yevmiye Defteri)"),
            ("ledger", "General Ledger (Defter-i Kebir)"),
            ("trial", "Trial Balance (Mizan)"),
        ],
        required=True,
        default="journal",
    )
    date_range_id = fields.Many2one(comodel_name="date.range", string="Date range")
    date_from = fields.Date(
        string="Start Date", required=True, default=lambda self: self._tr_default_dates()[0]
    )
    date_to = fields.Date(
        string="End Date", required=True, default=lambda self: self._tr_default_dates()[1]
    )
    fiscal_year_from = fields.Date(compute="_compute_fiscal_year", string="Fiscal Year Start")
    fiscal_year_to = fields.Date(compute="_compute_fiscal_year", string="Fiscal Year End")
    lines_per_page = fields.Integer(
        default=36,
        help="Lines of the journal on each PDF page; each page ends with its total and the "
        "total carried forward.",
    )
    ledger_level = fields.Selection(
        selection=[("detail", "By account"), ("three", "By ledger account (3 digits)")],
        string="Ledger Grouping",
        default="detail",
        required=True,
    )
    trial_level = fields.Selection(
        selection=[
            ("both", "Ledger accounts and their accounts"),
            ("three", "Ledger accounts (3 digits)"),
            ("detail", "Accounts"),
        ],
        string="Trial Balance Level",
        default="both",
        required=True,
    )
    opening_mode = fields.Selection(
        selection=[
            ("year", "Entries of the fiscal year before the start date"),
            ("all", "All earlier entries (balances brought forward)"),
        ],
        string="Opening Balance",
        default="year",
        required=True,
        help="The opening balance of the general ledger and the trial balance. With an "
        "opening entry posted on the first day of the year, keep the fiscal year.",
    )
    account_ids = fields.Many2many(
        comodel_name="account.account",
        string="Accounts",
        help="Only these accounts in the general ledger (all when empty).",
    )
    hide_empty = fields.Boolean(
        string="Hide accounts without amounts",
        default=True,
    )

    # -- defaults and checks ----------------------------------------------------------------

    def _tr_default_dates(self):
        company = self.env.company
        return company._tr_book_fiscal_year(fields.Date.context_today(self))

    @api.depends("company_id", "date_from")
    def _compute_fiscal_year(self):
        for wizard in self:
            company = wizard.company_id or self.env.company
            if wizard.date_from:
                start, end = company._tr_book_fiscal_year(wizard.date_from)
            else:
                start = end = False
            wizard.fiscal_year_from = start
            wizard.fiscal_year_to = end

    @api.onchange("date_range_id")
    def _onchange_tr_date_range(self):
        if self.date_range_id:
            self.date_from = self.date_range_id.date_start
            self.date_to = self.date_range_id.date_end

    @api.constrains("date_from", "date_to", "company_id")
    def _check_tr_period(self):
        for wizard in self:
            if wizard.date_to < wizard.date_from:
                raise ValidationError(self.env._("The end date is before the start date."))
            if wizard.date_to > wizard.fiscal_year_to:
                raise ValidationError(
                    self.env._(
                        "A legal book covers one fiscal year: the period must end by %(end)s.",
                        end=wizard.fiscal_year_to,
                    )
                )

    @api.constrains("lines_per_page")
    def _check_tr_lines_per_page(self):
        for wizard in self:
            if wizard.lines_per_page < 5:
                raise ValidationError(self.env._("A page holds at least 5 lines."))

    # -- export ------------------------------------------------------------------------------

    def _prepare_report_data(self):
        data = super()._prepare_report_data()
        data.update(
            {
                "book": self.book,
                "company_id": (self.company_id or self.env.company).id,
                "account_financial_report_lang": self.env.lang,
            }
        )
        return data

    def _export(self, report_type):
        self.ensure_one()
        report_name = XLSX_REPORT if report_type == "xlsx" else BOOK_REPORTS[self.book]
        report = self.env["ir.actions.report"].search(
            [("report_name", "=", report_name), ("report_type", "=", report_type)], limit=1
        )
        # the books use their own layout: no company document layout to configure first
        return report.report_action(self, data=self._prepare_report_data(), config=False)

    # -- common data -------------------------------------------------------------------------

    def _tr_company(self):
        return self.company_id or self.env.company

    def _tr_numbers(self):
        company = self._tr_company()
        return company._tr_book_entry_numbers(self.fiscal_year_from, self.fiscal_year_to)

    def _tr_line_domain(self, date_from, date_to):
        domain = [
            ("company_id", "=", self._tr_company().id),
            ("parent_state", "=", "posted"),
            ("display_type", "not in", NO_ACCOUNTING),
        ]
        if date_from:
            domain.append(("date", ">=", date_from))
        if date_to:
            domain.append(("date", "<=", date_to))
        return domain

    def _tr_accounts_info(self, accounts):
        """Code and name of each account, codes read in the report company."""
        company = self._tr_company()
        return {
            account.id: {
                "code": account.with_company(company).code or "",
                "name": account.name or "",
                "carried": account.include_initial_balance,
            }
            for account in accounts.with_context(active_test=False)
        }

    def _tr_ledger_names(self):
        """The names of the three-digit ledger accounts, as ``{prefix: name}``."""
        company = self._tr_company()
        accounts = (
            self.env["account.account"]
            .with_company(company)
            .with_context(active_test=False)
            .search([("company_ids", "in", company.ids)])
        )
        names = {}
        for account in sorted(accounts, key=lambda acc: len(acc.code or "")):
            code = account.code or ""
            prefix = code[:3]
            if len(prefix) == 3 and set(code[3:]) <= {"0"} and prefix not in names:
                names[prefix] = account.name
        known = {
            company.cash_account_code_prefix: self.env._("Cash"),
            company.bank_account_code_prefix: self.env._("Banks"),
        }
        for prefix, name in known.items():
            if prefix and len(prefix) == 3:
                names.setdefault(prefix, name)
        return names

    @staticmethod
    def _tr_split(balance):
        """A balance as its debit balance and its credit balance."""
        return (balance, 0.0) if balance > 0 else (0.0, -balance)

    def _tr_header(self, title):
        company = self._tr_company()
        return {
            "title": title,
            "company": company.display_name,
            "vat": company.vat or "",
            "currency": company.currency_id,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "fiscal_year_from": self.fiscal_year_from,
            "fiscal_year_to": self.fiscal_year_to,
        }

    # -- the journal ---------------------------------------------------------------------

    def _tr_journal_data(self):
        """The entries of the period in the order of their number, then the pages."""
        self.ensure_one()
        numbers = self._tr_numbers()
        lines = self.env["account.move.line"].search(
            self._tr_line_domain(self.date_from, self.date_to)
        )
        info = self._tr_accounts_info(lines.account_id)
        by_move = defaultdict(list)
        for line in lines:
            by_move[line.move_id].append(line)
        entries = []
        for move in sorted(by_move, key=lambda m: (numbers.get(m.id, 0), m.id)):
            move_lines = sorted(by_move[move], key=lambda ln: (ln.credit > ln.debit, ln.id))
            rows = []
            for line in move_lines:
                account = info[line.account_id.id]
                rows.append(
                    {
                        "code": account["code"],
                        "account": account["name"],
                        "label": self._limit_text(line.name or move.ref or ""),
                        "debit": line.debit,
                        "credit": line.credit,
                    }
                )
            entries.append(
                {
                    "number": numbers.get(move.id, 0),
                    "date": move.date,
                    "move": move.name,
                    "move_id": move.id,
                    "ref": self._limit_text(move.ref or ""),
                    "journal": move.journal_id.code,
                    "lines": rows,
                    "debit": sum(row["debit"] for row in rows),
                    "credit": sum(row["credit"] for row in rows),
                }
            )
        data = self._tr_header(self.env._("Journal"))
        data.update(
            {
                "entries": entries,
                "debit": sum(entry["debit"] for entry in entries),
                "credit": sum(entry["credit"] for entry in entries),
                "pages": self._tr_journal_pages(entries),
            }
        )
        return data

    def _tr_journal_pages(self, entries):
        """The journal cut into pages of ``lines_per_page`` rows, with the totals carried from
        page to page (nakli yekün)."""
        rows = []
        for entry in entries:
            rows.append({"kind": "entry", "entry": entry})
            rows.extend({"kind": "line", "line": line} for line in entry["lines"])
            rows.append({"kind": "total", "entry": entry})
        size = max(self.lines_per_page or 36, 5)
        pages = []
        carried_debit = carried_credit = 0.0
        for start in range(0, len(rows), size) or [0]:
            chunk = rows[start : start + size]
            debit = sum(row["line"]["debit"] for row in chunk if row["kind"] == "line")
            credit = sum(row["line"]["credit"] for row in chunk if row["kind"] == "line")
            pages.append(
                {
                    "number": len(pages) + 1,
                    "rows": chunk,
                    "brought_debit": carried_debit,
                    "brought_credit": carried_credit,
                    "page_debit": debit,
                    "page_credit": credit,
                    "carried_debit": carried_debit + debit,
                    "carried_credit": carried_credit + credit,
                }
            )
            carried_debit += debit
            carried_credit += credit
        pages[-1]["last"] = True
        return pages

    # -- opening balances ------------------------------------------------------------------

    def _tr_opening_balances(self):
        """The balance of each account before the start date, as ``{account id: balance}``."""
        company = self._tr_company()
        Line = self.env["account.move.line"]
        balances = defaultdict(float)
        if self.date_from > self.fiscal_year_from:
            groups = Line._read_group(
                self._tr_line_domain(
                    self.fiscal_year_from, fields.Date.subtract(self.date_from, days=1)
                ),
                ["account_id"],
                ["balance:sum"],
            )
            for account, balance in groups:
                balances[account.id] += balance
        if self.opening_mode == "all":
            before = fields.Date.subtract(self.fiscal_year_from, days=1)
            groups = Line._read_group(
                self._tr_line_domain(False, before), ["account_id"], ["balance:sum"]
            )
            result = 0.0
            for account, balance in groups:
                if account.include_initial_balance:
                    balances[account.id] += balance
                else:
                    result += balance
            if not company.currency_id.is_zero(result):
                unaffected = self.env["account.account"].search(
                    [
                        *self.env["account.account"]._check_company_domain(company),
                        ("account_type", "=", "equity_unaffected"),
                    ],
                    limit=1,
                )
                balances[unaffected.id or 0] += result
        return {
            key: value for key, value in balances.items() if not company.currency_id.is_zero(value)
        }

    def _tr_result_info(self):
        return {"code": "", "name": self.env._("Earlier years' profit and loss"), "carried": True}

    # -- the general ledger ----------------------------------------------------------------

    def _tr_ledger_data(self):
        self.ensure_one()
        numbers = self._tr_numbers()
        domain = self._tr_line_domain(self.date_from, self.date_to)
        if self.account_ids:
            domain.append(("account_id", "in", self.account_ids.ids))
        lines = self.env["account.move.line"].search(domain)
        opening = self._tr_opening_balances()
        if self.account_ids:
            opening = {key: value for key, value in opening.items() if key in self.account_ids.ids}
        accounts = lines.account_id | self.env["account.account"].browse(
            [key for key in opening if key]
        )
        info = self._tr_accounts_info(accounts)
        info[0] = self._tr_result_info()
        three = self.ledger_level == "three"
        names = self._tr_ledger_names() if three else {}

        def key_of(account_id):
            code = info[account_id]["code"]
            return code[:3] if three and code else code

        groups = {}

        def group(account_id):
            key = key_of(account_id)
            if key not in groups:
                name = names.get(key) if three else None
                groups[key] = {
                    "code": key,
                    "name": name or info[account_id]["name"],
                    "opening": 0.0,
                    "lines": [],
                }
            return groups[key]

        for account_id, balance in opening.items():
            group(account_id)["opening"] += balance
        for line in lines:
            group(line.account_id.id)["lines"].append(line)
        accounts_out = []
        for key in sorted(groups):
            current = groups[key]
            balance = current["opening"]
            rows = []
            ordered = sorted(
                current["lines"], key=lambda ln: (numbers.get(ln.move_id.id, 0), ln.id)
            )
            for line in ordered:
                balance += line.debit - line.credit
                rows.append(
                    {
                        "date": line.date,
                        "number": numbers.get(line.move_id.id, 0),
                        "move": line.move_id.name,
                        "move_id": line.move_id.id,
                        "code": info[line.account_id.id]["code"],
                        "label": self._limit_text(line.name or line.move_id.ref or ""),
                        "debit": line.debit,
                        "credit": line.credit,
                        "balance": balance,
                    }
                )
            debit = sum(row["debit"] for row in rows)
            credit = sum(row["credit"] for row in rows)
            if self.hide_empty and not rows and not current["opening"]:
                continue
            opening_debit, opening_credit = self._tr_split(current["opening"])
            accounts_out.append(
                {
                    "code": current["code"],
                    "name": current["name"],
                    "opening": current["opening"],
                    "opening_debit": opening_debit,
                    "opening_credit": opening_credit,
                    "rows": rows,
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                }
            )
        data = self._tr_header(self.env._("General Ledger"))
        data.update(
            {
                "accounts": accounts_out,
                "debit": sum(acc["debit"] for acc in accounts_out),
                "credit": sum(acc["credit"] for acc in accounts_out),
            }
        )
        return data

    # -- the trial balance -----------------------------------------------------------------

    def _tr_trial_row(self, code, name, opening, debit, credit, level):
        balance = opening + debit - credit
        opening_debit, opening_credit = self._tr_split(opening)
        debit_balance, credit_balance = self._tr_split(balance)
        return {
            "code": code,
            "name": name,
            "level": level,
            "opening_debit": opening_debit,
            "opening_credit": opening_credit,
            "debit": debit,
            "credit": credit,
            "debit_balance": debit_balance,
            "credit_balance": credit_balance,
        }

    def _tr_trial_data(self):
        self.ensure_one()
        company = self._tr_company()
        groups = self.env["account.move.line"]._read_group(
            self._tr_line_domain(self.date_from, self.date_to),
            ["account_id"],
            ["debit:sum", "credit:sum"],
        )
        moves = {account.id: (debit, credit) for account, debit, credit in groups}
        opening = self._tr_opening_balances()
        accounts = self.env["account.account"].browse(
            [key for key in set(moves) | set(opening) if key]
        )
        info = self._tr_accounts_info(accounts)
        info[0] = self._tr_result_info()
        details = []
        for account_id in set(moves) | set(opening):
            debit, credit = moves.get(account_id, (0.0, 0.0))
            start = opening.get(account_id, 0.0)
            if self.hide_empty and not (debit or credit or start):
                continue
            details.append(
                self._tr_trial_row(
                    info[account_id]["code"], info[account_id]["name"], start, debit, credit, 1
                )
            )
        details.sort(key=lambda row: row["code"])
        names = self._tr_ledger_names()
        by_prefix = defaultdict(list)
        for row in details:
            by_prefix[row["code"][:3]].append(row)
        rows = []
        ledgers = []
        for prefix in sorted(by_prefix):
            members = by_prefix[prefix]
            start = sum(row["opening_debit"] - row["opening_credit"] for row in members)
            ledger = self._tr_trial_row(
                prefix,
                names.get(prefix) or members[0]["name"],
                start,
                sum(row["debit"] for row in members),
                sum(row["credit"] for row in members),
                0,
            )
            # a ledger account's balance is the net of its sub-accounts
            ledgers.append(ledger)
            if self.trial_level in ("both", "three"):
                rows.append(ledger)
            if self.trial_level in ("both", "detail"):
                rows.extend(members)
        # the totals of the level shown: at the ledger level the balances are netted
        counted = ledgers if self.trial_level == "three" else details
        totals = {
            key: sum(row[key] for row in counted)
            for key in (
                "opening_debit",
                "opening_credit",
                "debit",
                "credit",
                "debit_balance",
                "credit_balance",
            )
        }
        data = self._tr_header(self.env._("Trial Balance"))
        data.update(
            {
                "rows": rows,
                "totals": totals,
                "with_opening": any(
                    not company.currency_id.is_zero(row["opening_debit"] + row["opening_credit"])
                    for row in details
                ),
                "level": self.trial_level,
            }
        )
        return data
