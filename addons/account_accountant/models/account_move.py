# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools.misc import formatLang


class CompleteAccountMove(models.Model):
    _inherit = "account.move"

    move_attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Preview Attachments",
        compute="_calc_move_preview_attachments",
    )

    def _calc_move_preview_attachments(self):
        att_model = self.env["ir.attachment"]
        for move in self:
            atts = att_model.search([("res_model", "=", "account.move"), ("res_id", "=", move.id)])
            if move.statement_line_ids:
                atts |= move.statement_line_ids.mapped("statement_id.attachment_ids")
            move.move_attachment_ids = atts

    def set_moves_checked(self):
        if not self.env.user.has_group("account.group_account_user"):
            raise AccessError(_("Only Bookkeepers and Accounting Managers can review entries."))
        for move in self:
            if move.review_state in ("todo", "anomaly"):
                move.write({"review_state": "reviewed"})
        return True


class CompleteAccountMoveLine(models.Model):
    _inherit = "account.move.line"

    edit_balance = fields.Monetary(
        string="Editable Balance",
        currency_field="company_currency_id",
        compute="_calc_edit_balance",
        inverse="_inv_edit_balance",
    )
    full_amount_switch_html = fields.Html(
        string="Reconciliation Hint",
        compute="_calc_full_amount_switch_html",
        sanitize=False,
    )

    @api.depends("balance")
    def _calc_edit_balance(self):
        for line in self:
            line.edit_balance = line.balance

    def _inv_edit_balance(self):
        for line in self:
            bal = line.edit_balance
            line.with_context(
                skip_account_move_synchronization=True, check_move_validity=False
            ).write(
                {
                    "debit": bal if bal > 0 else 0.0,
                    "credit": -bal if bal < 0 else 0.0,
                    "amount_currency": bal,
                }
            )

    @api.depends("balance", "matched_debit_ids", "matched_credit_ids", "move_id")
    def _calc_full_amount_switch_html(self):
        for line in self:
            matched_moves = (
                line.matched_debit_ids.mapped("debit_move_id.move_id")
                | line.matched_credit_ids.mapped("credit_move_id.move_id")
            ) - line.move_id
            m_move = matched_moves[:1]
            if not m_move:
                line.full_amount_switch_html = False
                continue
            cur = line.company_currency_id
            if cur.is_zero(m_move.amount_residual):
                line.full_amount_switch_html = Markup(
                    '<span class="fst-italic text-muted">'
                    '<span class="text-info">%s</span> %s'
                    "</span>"
                ) % (
                    escape(m_move.name),
                    escape(_("will be entirely paid by the transaction.")),
                )
            else:
                rem = formatLang(self.env, abs(m_move.amount_residual), currency_obj=cur)
                full_amt = abs(line.balance) + abs(m_move.amount_residual)
                signed_full = full_amt if line.balance >= 0 else -full_amt
                line.full_amount_switch_html = Markup(
                    '<span class="fst-italic text-muted">'
                    '<span class="text-info">%s</span> %s (%s). '
                    '<a href="#" class="o_apply_amount_btn text-info" data-amount="%.2f">%s</a>'
                    "</span>"
                ) % (
                    escape(m_move.name),
                    escape(_("is partially paid; open remainder")),
                    escape(rem),
                    signed_full,
                    escape(_("Pay full amount")),
                )

    def write(self, vals):
        if self.env.context.get("bank_rec_edit_line"):
            moves = self.mapped("move_id")
            st_lines = moves.mapped("statement_line_ids")
            st_lines._ensure_not_hashed()
            posted = moves.filtered(lambda m: m.state == "posted")
            if posted:
                posted.with_context(skip_account_move_synchronization=True).button_draft()
            res = super(
                CompleteAccountMoveLine,
                self.with_context(
                    skip_account_move_synchronization=True,
                    check_move_validity=False,
                    bank_rec_edit_line=False,
                ),
            ).write(vals)
            for st in st_lines:
                st._rebuild_suspense_and_post(keep_other_lines=True)
            if posted:
                still_draft = posted.filtered(lambda m: m.state == "draft")
                if still_draft:
                    still_draft.with_context(skip_account_move_synchronization=True).action_post()
            return res
        return super().write(vals)

    def action_save_bank_rec_edit_line(self):
        self.ensure_one()
        st_line = self.move_id.statement_line_ids[:1]
        if st_line and not st_line.move_id.inalterable_hash:
            st_line._rebuild_suspense_and_post(keep_other_lines=True)
        return {"type": "ir.actions.act_window_close"}

    def action_mark_line_to_review(self):
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_user"):
            raise AccessError(_("Only Bookkeepers and Accounting Managers can flag for review."))
        self.move_id.write({"review_state": "todo"})
        return self.action_save_bank_rec_edit_line()

    def action_reconcile(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Reconcile Journal Items"),
            "res_model": "account.reconcile.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"active_ids": self.ids, "active_model": "account.move.line"},
        }

    def action_split_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Split Journal Item"),
            "res_model": "account.split.journal.item.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_move_line_id": self.id},
        }
