# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval


class CompleteTransferRule(models.Model):
    _name = "account.transfer.model"
    _description = "Account Transfer Model"

    name = fields.Char(string="Description", required=True)
    active = fields.Boolean(default=True)
    frequency = fields.Selection(
        selection=[
            ("month", "Monthly"),
            ("quarter", "Quarterly"),
            ("year", "Yearly"),
        ],
        string="Frequency",
        required=True,
        default="month",
    )
    date_start = fields.Date(
        string="Start Date",
        required=True,
        default=lambda self: self.env.company.compute_fiscalyear_dates(
            fields.Date.context_today(self))["date_from"],
    )
    date_stop = fields.Date(string="Stop Date")
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Journal",
        required=True,
        domain="[('type', '=', 'general')]",
        default=lambda self: self.env["account.journal"].search(
            [
                ("type", "=", "general"),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
        ),
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        related="journal_id.company_id",
        store=True,
        readonly=True,
    )
    account_ids = fields.Many2many(
        comodel_name="account.account",
        relation="account_model_rel",
        string="Source Accounts",
        domain="[('account_type', '!=', 'off_balance')]",
    )
    line_ids = fields.One2many(
        comodel_name="account.transfer.model.line",
        inverse_name="transfer_model_id",
        string="Destination Lines",
    )
    move_ids = fields.One2many(
        comodel_name="account.move",
        inverse_name="transfer_model_id",
        string="Transfers",
    )
    move_ids_count = fields.Integer(
        string="Transfers Count", compute="_compute_move_ids_count")
    has_draft_moves = fields.Boolean(
        string="Has Draft Moves", compute="_compute_has_draft_moves")
    total_percent = fields.Float(
        string="Total Rate (%)",
        compute="_compute_total_percent",
        digits=(16, 6),
    )
    state = fields.Selection(
        selection=[
            ("disabled", "Disabled"),
            ("in_progress", "In Progress"),
        ],
        string="Status",
        required=True,
        default="disabled",
        readonly=True,
    )
    conditions = fields.Char(
        string="Additional Conditions",
        default="[]",
        help=(
            "Python domain applied on account.move.line when computing the "
            "transfer, e.g. [('debit', '>', 0)]"
        ),
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends("move_ids")
    def _compute_move_ids_count(self) -> None:
        for rec in self:
            rec.move_ids_count = len(rec.move_ids)

    @api.depends("move_ids.state")
    def _compute_has_draft_moves(self) -> None:
        for rec in self:
            rec.has_draft_moves = any(move.state == "draft" for move in rec.move_ids)

    @api.depends("line_ids.percent")
    def _compute_total_percent(self) -> None:
        for rec in self:
            rec.total_percent = sum(rec.line_ids.mapped("percent"))

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains("line_ids")
    def _check_total_percent(self) -> None:
        for rec in self:
            if rec.line_ids and not (0.0 < rec.total_percent <= 100.0 + 1e-6):
                raise ValidationError(_(
                    "The sum of the rates of the destination lines of "
                    "'%(name)s' must be greater than 0 and not exceed 100%%.",
                    name=rec.name,
                ))

    @api.ondelete(at_uninstall=False)
    def _unlink_with_check_moves(self) -> None:
        if any(self.move_ids):
            raise UserError(_(
                "You cannot delete a transfer model that already has transfers. "
                "Please delete its transfers first."))

    # ------------------------------------------------------------------
    # ORM overrides
    # ------------------------------------------------------------------
    def copy(self, default: dict | None = None) -> "CompleteTransferRule":
        data = dict(default or {})
        data["state"] = "disabled"
        new = super().copy(default=data)
        for rec, new_rec in zip(self, new, strict=False):
            # Deep-copy the source accounts links and the destination lines.
            new_rec.account_ids = rec.account_ids
            for line in rec.line_ids:
                line.copy({
                    "transfer_model_id": new_rec.id,
                    "sequence": line.sequence,
                })
        return new

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def action_enable(self) -> None:
        for rec in self:
            rec.state = "in_progress"

    def action_disable(self) -> None:
        for rec in self:
            rec.state = "disabled"

    def action_archive(self) -> None:
        self.action_disable()
        super().action_archive()

    # ------------------------------------------------------------------
    # Engine
    # ------------------------------------------------------------------
    @api.model
    def action_cron_auto_transfer(self) -> None:
        rules = self.search([("state", "=", "in_progress")])
        rules.action_perform_auto_transfer()

    def action_perform_auto_transfer(self, date: date | str | None = None) -> None:
        for rec in self:
            today = fields.Date.to_date(date) if date else fields.Date.context_today(rec)
            end_limit = min(rec.date_stop, today) if rec.date_stop else today
            current_date = rec._determine_start_date()
            while current_date and current_date <= end_limit:
                next_date = rec._get_next_move_date(current_date)
                if not next_date or next_date < current_date:
                    break
                rec._create_or_update_move_for_period(current_date, next_date)
                current_date = next_date + timedelta(days=1)

    def _determine_start_date(self) -> date:
        """Effective start date: never touch a locked period (R19, A21).

        The effective start date is the latest among the transfer model's
        configured start date, the first day of the fiscal-year lock month
        and the first day of the hard lock month, so locked periods are
        never created or modified.
        """
        self.ensure_one()
        company = self.company_id
        lock_dates = [
            d for d in (company.fiscalyear_lock_date, company.hard_lock_date) if d
        ]
        if not lock_dates:
            return self.date_start
        lock_date = max(lock_dates)
        if lock_date <= self.date_start:
            return self.date_start
        span = {"month": 1, "quarter": 3, "year": 12}.get(self.frequency, 1)
        start = self.date_start
        months = (lock_date.year - start.year) * 12 + (lock_date.month - start.month)
        periods = months // span
        if periods <= 0:
            return start
        total = start.year * 12 + (start.month - 1) + periods * span
        return date(total // 12, total % 12 + 1, 1)

    def _get_next_move_date(self, start_date: date) -> date:
        self.ensure_one()
        if self.frequency == "month":
            next_date = ((start_date.replace(day=1)
                          + timedelta(days=32)).replace(day=1)
                         - timedelta(days=1))
        elif self.frequency == "quarter":
            quarter_end_month = ((start_date.month - 1) // 3 + 1) * 3
            next_date = ((start_date.replace(month=quarter_end_month, day=1)
                          + timedelta(days=32)).replace(day=1)
                         - timedelta(days=1))
        else:  # year
            next_date = start_date.replace(month=12, day=31)
        if self.date_stop and next_date > self.date_stop:
            next_date = self.date_stop
        return next_date

    def _get_move_for_period(self, start_date: date, end_date: date) -> models.Model:
        self.ensure_one()
        return self.move_ids.filtered(
            lambda m: m.date == end_date)

    def _get_transfer_move_lines_values(
        self, start_date: date, end_date: date
    ) -> list[tuple[models.Model, float]]:
        """Group the posted balances of the source accounts per account.

        :return: list of (account.account record, net amount) where the net
                 amount is computed as sum(debit) - sum(credit).
        """
        self.ensure_one()
        domain = [
            ("account_id", "in", self.account_ids.ids),
            ("company_id", "=", self.company_id.id),
            ("date", ">=", start_date),
            ("date", "<=", end_date),
            ("parent_state", "=", "posted"),
        ]
        domain += safe_eval(self.conditions or "[]")
        grouped: dict[models.Model, float] = {}
        for line in self.env["account.move.line"].search(domain):
            grouped.setdefault(line.account_id, 0.0)
            grouped[line.account_id] += line.debit - line.credit
        return [(account, amount) for account, amount in grouped.items() if amount]

    def _create_or_update_move_for_period(
        self, start_date: date, end_date: date
    ) -> models.Model:
        self.ensure_one()
        existing_move = self._get_move_for_period(start_date, end_date)
        if existing_move.filtered(lambda m: m.state == "posted"):
            return existing_move
        # Never create or modify an entry on or before a lock date (A21).
        lock_dates = [
            d for d in (
                self.company_id.fiscalyear_lock_date,
                self.company_id.hard_lock_date,
            ) if d
        ]
        if lock_dates and end_date <= max(lock_dates):
            return existing_move or self.env["account.move"]

        source_lines = self._get_transfer_move_lines_values(start_date, end_date)
        total = sum(amount for _, amount in source_lines)

        currency = self.company_id.currency_id
        total_pct = sum(self.line_ids.mapped('percent'))
        full_transfer = abs(total_pct - 100.0) < 1e-6

        move_lines = []
        dest_lines_sorted = self.line_ids.sorted(key=lambda ln: (ln.sequence, ln.id))
        if dest_lines_sorted and source_lines:
            # Build destination lines proportional to total, and reversing source lines
            dest_totals = []
            allocated = 0.0
            for idx, line in enumerate(dest_lines_sorted):
                if full_transfer and idx == len(dest_lines_sorted) - 1:
                    amt = currency.round(total - allocated)
                else:
                    amt = currency.round(total * line.percent / 100.0)
                    allocated += amt
                if amt:
                    dest_totals.append((line.account_id.id, amt))

            transferred_total = currency.round(sum(a for _, a in dest_totals))
            if transferred_total:
                ratio = transferred_total / total if total else 0.0
                src_allocated = 0.0
                for idx, (account, amount) in enumerate(source_lines):
                    if idx == len(source_lines) - 1:
                        src_amt = currency.round(transferred_total - src_allocated)
                    else:
                        src_amt = currency.round(amount * ratio)
                        src_allocated += src_amt
                    if src_amt > 0:
                        move_lines.append({
                            'name': f'{self.name}: {start_date} --> {end_date}',
                            'account_id': account.id,
                            'credit': src_amt,
                            'debit': 0.0,
                        })
                    elif src_amt < 0:
                        move_lines.append({
                            'name': f'{self.name}: {start_date} --> {end_date}',
                            'account_id': account.id,
                            'debit': -src_amt,
                            'credit': 0.0,
                        })
                for dest_acc_id, amt in dest_totals:
                    if amt > 0:
                        move_lines.append({
                            'name': f'{self.name}: {start_date} --> {end_date}',
                            'account_id': dest_acc_id,
                            'debit': amt,
                            'credit': 0.0,
                        })
                    elif amt < 0:
                        move_lines.append({
                            'name': f'{self.name}: {start_date} --> {end_date}',
                            'account_id': dest_acc_id,
                            'credit': -amt,
                            'debit': 0.0,
                        })

        if not move_lines and not existing_move:
            return self.env['account.move']

        line_cmds = [(0, 0, vals) for vals in move_lines]
        if existing_move:
            draft_moves = existing_move.filtered(lambda m: m.state == 'draft')
            if draft_moves:
                draft_move = draft_moves[:1]
                draft_move.write({
                    'date': end_date,
                    'ref': f'{self.name}: {start_date} --> {end_date}',
                    'line_ids': [(5, 0, 0)] + line_cmds,
                })
                return draft_move
            return existing_move

        move_values = {
            'journal_id': self.journal_id.id,
            'company_id': self.company_id.id,
            'date': end_date,
            'ref': f'{self.name}: {start_date} --> {end_date}',
            'transfer_model_id': self.id,
            'line_ids': line_cmds,
        }
        return self.env['account.move'].create(move_values)


class CompleteTransferRuleLine(models.Model):
    _name = "account.transfer.model.line"
    _description = "Account Transfer Model Line"
    _order = "sequence, id"

    transfer_model_id = fields.Many2one(
        comodel_name="account.transfer.model",
        string="Transfer Model",
        required=True,
        ondelete="cascade",
        index=True,
    )
    account_id = fields.Many2one(
        comodel_name="account.account",
        string="Destination Account",
        required=True,
        domain="[('account_type', '!=', 'off_balance')]",
    )
    percent = fields.Float(string="Rate (%)", required=True, default=100.0)
    sequence = fields.Integer(default=10)

    _unique_account_per_model = models.Constraint(
        "unique(transfer_model_id, account_id)",
        "Each destination account can only appear once per transfer model.",
    )

    @api.model_create_multi
    def create(self, vals_list: list[dict]) -> "CompleteTransferRuleLine":
        for vals in vals_list:
            if not vals.get("account_id"):
                raise ValidationError(_(
                    "Each destination line of a transfer model must have an account."))
        return super().create(vals_list)

    @api.constrains("account_id")
    def _check_account_id(self) -> None:
        for line in self:
            if not line.account_id:
                raise ValidationError(_(
                    "Each destination line of a transfer model must have an account."))
