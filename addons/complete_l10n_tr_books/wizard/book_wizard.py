# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard of the legal books and the data each book shows."""

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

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
        default=45,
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
    trial_totals = fields.Selection(
        selection=[
            ("cumulative", "From the start of the fiscal year"),
            ("period", "Period only, with opening balances"),
        ],
        string="Trial Balance Totals",
        default="cumulative",
        required=True,
        help="Cumulative: the debit and credit totals run from the first day of the fiscal "
        "year to the end date, as in Turkish practice. Period only: the totals of the chosen "
        "period, with the balance before it in opening columns.",
    )
    account_ids = fields.Many2many(
        comodel_name="account.account",
        string="Accounts",
        help="Only these accounts in the general ledger (all when empty).",
    )
    tr_currency_notice = fields.Char(
        compute="_compute_tr_currency_notice",
        string="Currency Notice",
        help="Shown when the legal entity's currency is not the Turkish lira.",
    )
    hide_empty = fields.Boolean(
        string="Hide accounts without amounts",
        default=True,
        help="When unticked, the general ledger and the trial balance list every active "
        "account of the company, also those without any entry.",
    )

    # -- defaults and checks ----------------------------------------------------------------

    def _tr_default_dates(self):
        company = self.env.company
        return company._tr_book_fiscal_year(fields.Date.context_today(self))

    @api.depends("company_id", "date_from")
    def _compute_fiscal_year(self):
        for wizard in self:
            company = (wizard.company_id or self.env.company)._tr_book_root()
            if wizard.date_from:
                start, end = company._tr_book_fiscal_year(wizard.date_from)
            else:
                start = end = False
            wizard.fiscal_year_from = start
            wizard.fiscal_year_to = end

    @api.depends("company_id")
    def _compute_tr_currency_notice(self):
        for wizard in self:
            company = (wizard.company_id or self.env.company)._tr_book_root()
            wizard.tr_currency_notice = self._tr_currency_notice_of(company)

    def _tr_currency_notice_of(self, company):
        """A notice when the books are not in Turkish lira (VUK art. 215): the books are made
        in the company's currency all the same."""
        currency = company.currency_id
        if not currency or currency.name == "TRY":
            return False
        return self.env._(
            "The books of %(company)s are in %(currency)s, its currency, not in Turkish lira "
            "(TRY).",
            company=company.display_name,
            currency=currency.name,
        )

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
        """The root company of the legal entity whose books are made. The books hold every
        branch: the user must have access to all companies of the entity."""
        company = self.company_id or self.env.company
        if not self.env.su and company not in self.env.user.company_ids:
            raise AccessError(
                self.env._("You have no access to the company %(company)s.", company=company.name)
            )
        root = company._tr_book_root()
        missing = root._tr_book_companies() - self.env.user.company_ids
        if not self.env.su and missing:
            raise AccessError(
                self.env._(
                    "The legal books of %(root)s hold the entries of all its branches; you have "
                    "no access to %(missing)s.",
                    root=root.name,
                    missing=", ".join(missing.mapped("name")),
                )
            )
        return root.with_env(self.env)

    def _tr_entity_ids(self):
        return self._tr_company()._tr_book_companies().ids

    def _tr_numbers(self):
        return self._tr_company()._tr_book_entry_numbers(self.fiscal_year_from, self.fiscal_year_to)

    def _tr_line_where(self, date_from, date_to, account_ids=None):
        """The condition on the posted journal items of the legal entity."""
        where = [
            "line.company_id = ANY(%(companies)s)",
            "line.parent_state = 'posted'",
            "(line.display_type IS NULL OR line.display_type != ALL(%(no_accounting)s))",
        ]
        params = {"companies": self._tr_entity_ids(), "no_accounting": list(NO_ACCOUNTING)}
        if date_from:
            where.append("line.date >= %(date_from)s")
            params["date_from"] = date_from
        if date_to:
            where.append("line.date <= %(date_to)s")
            params["date_to"] = date_to
        if account_ids:
            where.append("line.account_id = ANY(%(accounts)s)")
            params["accounts"] = list(account_ids)
        return " AND ".join(where), params

    def _tr_read_lines(self, date_from, date_to, account_ids=None):
        """The journal items of the period, read in one query (the right to read journal
        items is checked; the company condition is the legal entity's)."""
        self.env["account.move.line"].check_access("read")
        self.env.flush_all()
        where, params = self._tr_line_where(date_from, date_to, account_ids)
        self.env.cr.execute(
            f"""
            SELECT line.move_id, line.account_id, line.name, line.debit, line.credit,
                   line.date, move.name, move.ref, journal.code
              FROM account_move_line AS line
              JOIN account_move AS move ON move.id = line.move_id
              JOIN account_journal AS journal ON journal.id = line.journal_id
             WHERE {where}
          ORDER BY line.move_id, line.credit > line.debit, line.id
            """,
            params,
        )
        keys = ("move_id", "account_id", "label", "debit", "credit", "date", "move", "ref")
        return [dict(zip(keys + ("journal",), row, strict=True)) for row in self.env.cr.fetchall()]

    def _tr_sums(self, date_from, date_to):
        """``{account id: (debit, credit)}`` of the posted journal items of the period."""
        self.env["account.move.line"].check_access("read")
        self.env.flush_all()
        where, params = self._tr_line_where(date_from, date_to)
        self.env.cr.execute(
            f"""
            SELECT line.account_id, SUM(line.debit), SUM(line.credit)
              FROM account_move_line AS line
             WHERE {where}
          GROUP BY line.account_id
            """,
            params,
        )
        return {account: (debit, credit) for account, debit, credit in self.env.cr.fetchall()}

    def _tr_accounts_info(self, account_ids):
        """Code and name of each account, codes read in the report company."""
        company = self._tr_company()
        accounts = (
            self.env["account.account"]
            .with_company(company)
            .with_context(active_test=False)
            .browse(list(account_ids))
        )
        return {
            account.id: {
                "code": account.code or "",
                "name": account.name or "",
                "carried": account.include_initial_balance,
            }
            for account in accounts
        }

    def _tr_entity_accounts(self):
        """The active accounts of the legal entity, for the books that list them all."""
        return (
            self.env["account.account"]
            .with_company(self._tr_company())
            .search([("company_ids", "in", self._tr_entity_ids())])
            .ids
        )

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
            "currency_notice": self._tr_currency_notice_of(company),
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
        lines = self._tr_read_lines(self.date_from, self.date_to)
        info = self._tr_accounts_info({line["account_id"] for line in lines})
        by_move = defaultdict(list)
        for line in lines:
            by_move[line["move_id"]].append(line)
        entries = []
        for move_id in sorted(by_move, key=lambda m: (numbers.get(m, 0), m)):
            move_lines = by_move[move_id]
            first = move_lines[0]
            rows = [
                {
                    "code": info[line["account_id"]]["code"],
                    "account": info[line["account_id"]]["name"],
                    "label": self._limit_text(line["label"] or first["ref"] or ""),
                    "debit": line["debit"],
                    "credit": line["credit"],
                }
                for line in move_lines
            ]
            entries.append(
                {
                    "number": numbers.get(move_id, 0),
                    "date": first["date"],
                    "move": first["move"],
                    "move_id": move_id,
                    "ref": self._limit_text(first["ref"] or ""),
                    "journal": first["journal"],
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
        page to page (nakli yekün). An entry that does not fit on what is left of a page starts
        the next one; an entry longer than a page goes on with its heading repeated."""
        rows = []
        for entry in entries:
            rows.append({"kind": "entry", "entry": entry})
            rows.extend({"kind": "line", "line": line, "entry": entry} for line in entry["lines"])
            rows.append({"kind": "total", "entry": entry})
        size = max(self.lines_per_page or 45, 5)
        pages = []
        carried_debit = carried_credit = 0.0
        index = 0
        while index < len(rows) or not pages:
            chunk = []
            if index < len(rows) and rows[index]["kind"] != "entry":
                chunk.append({"kind": "entry", "entry": rows[index]["entry"], "continued": True})
            while index < len(rows) and len(chunk) < size:
                row = rows[index]
                if row["kind"] == "entry" and chunk:
                    length = len(row["entry"]["lines"]) + 2
                    room = size - len(chunk)
                    # the whole entry on the next page when it fits there, and never a
                    # heading alone at the foot of a page
                    if (length > room and length <= size) or room < 2:
                        break
                chunk.append(row)
                index += 1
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

    def _tr_opening_balances(self, before):
        """The balance of each account before the day ``before``, as ``{account id:
        balance}``: the entries of the fiscal year before that day, and with the opening mode
        "all" every earlier entry (the profit and loss of earlier years on the unaffected
        earnings account)."""
        company = self._tr_company()
        balances = defaultdict(float)
        if before > self.fiscal_year_from:
            sums = self._tr_sums(self.fiscal_year_from, fields.Date.subtract(before, days=1))
            for account_id, (debit, credit) in sums.items():
                balances[account_id] += debit - credit
        if self.opening_mode == "all":
            sums = self._tr_sums(False, fields.Date.subtract(self.fiscal_year_from, days=1))
            info = self._tr_accounts_info(sums)
            result = 0.0
            for account_id, (debit, credit) in sums.items():
                if info[account_id]["carried"]:
                    balances[account_id] += debit - credit
                else:
                    result += debit - credit
            if not company.currency_id.is_zero(result):
                unaffected = (
                    self.env["account.account"]
                    .sudo()
                    .search(
                        [
                            *self.env["account.account"]._check_company_domain(company),
                            ("account_type", "=", "equity_unaffected"),
                        ],
                        limit=1,
                    )
                )
                if not unaffected:
                    raise UserError(
                        self.env._(
                            '%(company)s has no account of the type "Current Year Earnings" '
                            "to carry the profit and loss of earlier years forward. Create one "
                            "or bring the balances of the fiscal year only.",
                            company=company.name,
                        )
                    )
                balances[unaffected.id] += result
        return {
            key: value for key, value in balances.items() if not company.currency_id.is_zero(value)
        }

    # -- the general ledger ----------------------------------------------------------------

    def _tr_ledger_data(self):
        self.ensure_one()
        numbers = self._tr_numbers()
        lines = self._tr_read_lines(self.date_from, self.date_to, self.account_ids.ids)
        opening = self._tr_opening_balances(self.date_from)
        wanted = set(self.account_ids.ids)
        if wanted:
            opening = {key: value for key, value in opening.items() if key in wanted}
        account_ids = {line["account_id"] for line in lines} | set(opening)
        if not self.hide_empty:
            listed = self._tr_entity_accounts()
            account_ids |= {acc for acc in listed if not wanted or acc in wanted}
        info = self._tr_accounts_info(account_ids)
        three = self.ledger_level == "three"
        names = self._tr_ledger_names() if three else {}

        groups = {}

        def group(account_id):
            code = info[account_id]["code"]
            key = code[:3] if three and code else code
            if key not in groups:
                name = names.get(key) if three else None
                groups[key] = {
                    "code": key,
                    "name": name or info[account_id]["name"],
                    "opening": 0.0,
                    "lines": [],
                }
            return groups[key]

        for account_id in account_ids:
            group(account_id)["opening"] += opening.get(account_id, 0.0)
        for line in lines:
            group(line["account_id"])["lines"].append(line)
        accounts_out = []
        for key in sorted(groups):
            current = groups[key]
            balance = current["opening"]
            rows = []
            ordered = sorted(current["lines"], key=lambda ln: numbers.get(ln["move_id"], 0))
            for line in ordered:
                balance += line["debit"] - line["credit"]
                rows.append(
                    {
                        "date": line["date"],
                        "number": numbers.get(line["move_id"], 0),
                        "move": line["move"],
                        "move_id": line["move_id"],
                        "code": info[line["account_id"]]["code"],
                        "label": self._limit_text(line["label"] or line["ref"] or ""),
                        "debit": line["debit"],
                        "credit": line["credit"],
                        "balance": balance,
                    }
                )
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
                    "debit": sum(row["debit"] for row in rows),
                    "credit": sum(row["credit"] for row in rows),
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
        """The Mizan. Cumulative (the default, as in Turkish practice): the debit and credit
        totals run from the first day of the fiscal year to the end date, balances brought
        forward from earlier years (opening mode "all") counted in them like an opening
        entry. Period: the totals of the period, the balance before it in opening columns."""
        self.ensure_one()
        company = self._tr_company()
        cumulative = self.trial_totals == "cumulative"
        start = self.fiscal_year_from if cumulative else self.date_from
        moves = self._tr_sums(start, self.date_to)
        opening = self._tr_opening_balances(start)
        account_ids = set(moves) | set(opening)
        if not self.hide_empty:
            account_ids |= set(self._tr_entity_accounts())
        info = self._tr_accounts_info(account_ids)
        # cumulative: the balances brought forward from earlier years (opening "all") are in
        # the totals but not in the journal; the book says by how much
        brought_forward = (
            sum(value for value in opening.values() if value > 0) if cumulative else 0.0
        )
        details = []
        for account_id in account_ids:
            debit, credit = moves.get(account_id, (0.0, 0.0))
            before = opening.get(account_id, 0.0)
            if cumulative:
                # brought forward like an opening entry: in the totals
                debit += max(before, 0.0)
                credit += max(-before, 0.0)
                before = 0.0
            if self.hide_empty and not (debit or credit or before):
                continue
            details.append(
                self._tr_trial_row(
                    info[account_id]["code"], info[account_id]["name"], before, debit, credit, 1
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
            start_balance = sum(row["opening_debit"] - row["opening_credit"] for row in members)
            ledger = self._tr_trial_row(
                prefix,
                names.get(prefix) or members[0]["name"],
                start_balance,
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
                "with_opening": not cumulative
                and any(
                    not company.currency_id.is_zero(row["opening_debit"] + row["opening_credit"])
                    for row in details
                ),
                "cumulative": cumulative,
                "brought_forward": brought_forward,
                "totals_from": start,
                "level": self.trial_level,
            }
        )
        return data
