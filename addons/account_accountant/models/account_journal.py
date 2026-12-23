# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo.tools.misc import formatLang


class CompleteAccountJournal(models.Model):
    _inherit = "account.journal"

    def _select_action_to_open(self):
        self.ensure_one()
        if not self.env.context.get("action_name") and self.type in ("bank", "cash", "credit"):
            return "account_accountant.action_bank_statement_line_transactions_kanban"
        return super()._select_action_to_open()

    def _open_matching_widget(self, extra_ctx=None):
        self.ensure_one()
        ctx = {"default_journal_id": self.id, "search_default_journal_id": self.id}
        if extra_ctx:
            ctx.update(extra_ctx)
        return self.env["account.bank.statement.line"]._action_open_bank_reconciliation_widget(
            default_context=ctx, name=_("Bank Matching")
        )

    def open_action(self):
        self.ensure_one()
        action_name = self._select_action_to_open()
        if action_name.startswith("account_accountant."):
            return self._open_matching_widget()
        return super().open_action()

    def action_open_reconcile(self):
        return self._open_matching_widget({"search_default_not_matched": 1})

    def action_open_to_check(self):
        return self._open_matching_widget({"search_default_to_review": 1})

    def action_open_bank_transactions(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account_accountant.action_bank_statement_line_transactions"
        )
        action["context"] = {
            "default_journal_id": self.id,
            "search_default_journal_id": self.id,
        }
        return action

    def open_invalid_statements_action(self):
        return self._open_matching_widget({"search_default_invalid_statement": 1})

    def action_open_bank_balance_in_gl(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("account.action_account_moves_all")
        action["name"] = _("Journal Items — %s", self.name)
        action["domain"] = [
            ("account_id", "=", self.default_account_id.id),
            ("parent_state", "=", "posted"),
        ]
        action["context"] = {"search_default_posted": 1}
        return action

    def action_open_auto_reconcile_wizard(self):
        journal = self[:1]
        return {
            "type": "ir.actions.act_window",
            "name": _("Run Auto Reconciliation"),
            "res_model": "bank.rec.auto.reconcile.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_journal_id": journal.id} if journal else {},
        }

    @api.model
    def get_total_journal_amount(self, journal_id):
        journal = self.browse(int(journal_id)).exists()
        if not journal:
            return {"balance": 0.0, "balance_fmt": ""}
        currency = journal.currency_id or journal.company_id.currency_id
        dash = journal._get_journal_dashboard_data_batched().get(journal.id, {})
        amt = journal.current_statement_balance
        balance_fmt = dash.get("account_balance") or formatLang(
            self.env, amt, currency_obj=currency
        )
        return {
            "journal_id": journal.id,
            "journal_name": journal.display_name,
            "balance": amt,
            "balance_fmt": balance_fmt,
        }
