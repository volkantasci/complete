# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class CompleteBankRecAutoWizard(models.TransientModel):
    _name = "bank.rec.auto.reconcile.wizard"
    _description = "Automatic Bank Reconciliation Wizard"

    journal_id = fields.Many2one(
        "account.journal",
        string="Journal",
        domain=[("type", "in", ("bank", "cash", "credit"))],
    )
    from_date = fields.Date(string="From Date")
    to_date = fields.Date(string="To Date")
    line_count = fields.Integer(string="Unreconciled Lines", compute="_calc_line_count")

    def _build_domain(self):
        self.ensure_one()
        dom = [("is_reconciled", "=", False), ("move_id.state", "=", "posted")]
        if self.journal_id:
            dom.append(("journal_id", "=", self.journal_id.id))
        if self.from_date:
            dom.append(("date", ">=", self.from_date))
        if self.to_date:
            dom.append(("date", "<=", self.to_date))
        return dom

    @api.depends("journal_id", "from_date", "to_date")
    def _calc_line_count(self):
        st_model = self.env["account.bank.statement.line"]
        for wiz in self:
            wiz.line_count = st_model.search_count(wiz._build_domain())

    def action_run_auto_reconcile(self):
        self.ensure_one()
        lines = self.env["account.bank.statement.line"].search(self._build_domain(), limit=200)
        count = lines._try_auto_reconcile_statement_lines()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Auto Reconciliation Finished"),
                "message": _("%s bank transaction(s) reconciled.", count),
                "type": "success" if count else "info",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


class CompleteAccountReconcileWizard(models.TransientModel):
    _name = "account.reconcile.wizard"
    _description = "Manual Journal Items Reconciliation Wizard"

    move_line_ids = fields.Many2many("account.move.line", string="Journal Items")
    allow_partials = fields.Boolean(string="Allow Partial Reconciliation", default=True)
    writeoff_account_id = fields.Many2one("account.account", string="Write-Off Account")
    writeoff_label = fields.Char(string="Write-Off Label", default="Write-Off")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get("active_model") == "account.move.line":
            active_ids = self.env.context.get("active_ids", [])
            if active_ids:
                res["move_line_ids"] = [Command.set(active_ids)]
        return res

    def reconcile(self):
        self.ensure_one()
        lines = self.move_line_ids.filtered(lambda ml: not ml.reconciled)
        if len(lines) < 2:
            raise UserError(_("Select at least two unreconciled journal items."))
        lines.reconcile()
        return {"type": "ir.actions.act_window_close"}


class CompleteAccountAutoReconcileWizard(models.TransientModel):
    _name = "account.auto.reconcile.wizard"
    _description = "Batch Account Auto-Reconcile Wizard"

    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    from_date = fields.Date(string="From Date")
    to_date = fields.Date(string="To Date")
    account_ids = fields.Many2many(
        "account.account", string="Accounts", domain=[("reconcile", "=", True)]
    )
    partner_ids = fields.Many2many("res.partner", string="Partners")

    def auto_reconcile(self):
        self.ensure_one()
        dom = [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("account_id.reconcile", "=", True),
        ]
        if self.from_date:
            dom.append(("date", ">=", self.from_date))
        if self.to_date:
            dom.append(("date", "<=", self.to_date))
        if self.account_ids:
            dom.append(("account_id", "in", self.account_ids.ids))
        if self.partner_ids:
            dom.append(("partner_id", "in", self.partner_ids.ids))
        lines = self.env["account.move.line"].search(dom, order="date asc, id asc", limit=500)
        groups = {}
        for ml in lines:
            key = (ml.account_id.id, ml.partner_id.id)
            groups.setdefault(key, self.env["account.move.line"])
            groups[key] |= ml
        cur = self.company_id.currency_id
        for _key, grp in groups.items():
            if len(grp) >= 2 and cur.is_zero(sum(grp.mapped("amount_residual"))):
                grp.reconcile()
        return {"type": "ir.actions.act_window_close"}


class CompleteSplitJournalItemWizard(models.TransientModel):
    _name = "account.split.journal.item.wizard"
    _description = "Split Journal Item Wizard"

    move_line_id = fields.Many2one("account.move.line", string="Journal Item", required=True)
    split_amount = fields.Float(string="Split Amount", required=True)
    label = fields.Char(string="New Line Label")

    def action_split(self):
        self.ensure_one()
        line = self.move_line_id
        if self.split_amount <= 0 or self.split_amount >= abs(line.balance):
            raise UserError(_("Split amount must be strictly between 0 and the line balance."))
        sign = 1.0 if line.balance >= 0 else -1.0
        new_bal = sign * self.split_amount
        rem_bal = line.balance - new_bal
        st_line = line.move_id.statement_line_ids[:1]
        if st_line:
            st_line._ensure_not_hashed()
            line.with_context(bank_rec_edit_line=True).write({"edit_balance": rem_bal})
            st_line.set_account_bank_statement_line(
                line.account_id.id,
                label=self.label or line.name,
                partner_id=line.partner_id.id,
            )
        return {"type": "ir.actions.act_window_close"}


class CompleteChangeLockDate(models.TransientModel):
    _name = "account.change.lock.date"
    _description = "Change Accounting Lock Dates"

    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    fiscalyear_lock_date = fields.Date(string="Global Lock Date")
    tax_lock_date = fields.Date(string="Tax Return Lock Date")
    sale_lock_date = fields.Date(string="Sales Lock Date")
    purchase_lock_date = fields.Date(string="Purchase Lock Date")
    hard_lock_date = fields.Date(string="Hard Lock Date")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        comp = self.env.company
        for fname in (
            "fiscalyear_lock_date",
            "tax_lock_date",
            "sale_lock_date",
            "purchase_lock_date",
            "hard_lock_date",
        ):
            if fname in comp._fields:
                res[fname] = comp[fname]
        return res

    def change_lock_date(self):
        self.ensure_one()
        vals = {}
        for fname in (
            "fiscalyear_lock_date",
            "tax_lock_date",
            "sale_lock_date",
            "purchase_lock_date",
            "hard_lock_date",
        ):
            if fname in self.company_id._fields:
                vals[fname] = self[fname]
        if vals:
            self.company_id.sudo().write(vals)
        return {"type": "ir.actions.act_window_close"}
