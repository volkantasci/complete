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

    @api.depends("commercial_partner_id", "currency_id", "state", "payment_state")
    def _compute_payments_widget_to_reconcile_info(self):
        super()._compute_payments_widget_to_reconcile_info()
        for move in self:
            if (
                move.state != "draft"
                or move.payment_state not in ("not_paid", "partial")
                or not move.is_invoice(include_receipts=True)
                or not move._origin
                or not move.commercial_partner_id
            ):
                continue
            sign = 1 if move.is_inbound() else -1
            st_lines = self.env["account.bank.statement.line"].search(
                [
                    ("company_id", "=", move.company_id.id),
                    ("partner_id", "=", move.commercial_partner_id.id),
                    ("is_reconciled", "=", False),
                    ("move_id.state", "=", "posted"),
                ]
            )
            st_lines = st_lines.filtered(lambda line, s=sign: line.amount * s > 0)
            if not st_lines:
                continue
            widget = move.invoice_outstanding_credits_debits_widget or {
                "outstanding": True,
                "content": [],
                "move_id": move._origin.id,
                "title": _("Outstanding credits") if move.is_inbound() else _("Outstanding debits"),
            }
            content = list(widget.get("content", []))
            for st_line in st_lines:
                journal_currency = st_line.journal_id.currency_id or st_line.company_id.currency_id
                amount = abs(st_line.amount)
                if journal_currency != move.currency_id:
                    amount = journal_currency._convert(
                        amount, move.currency_id, move.company_id, st_line.date
                    )
                if move.currency_id.is_zero(amount):
                    continue
                _liq, susp, _others = st_line._seek_for_lines()
                line = susp[:1] or st_line.move_id.line_ids[:1]
                content.append(
                    {
                        "move_name": st_line.payment_ref or st_line.move_id.name,
                        "amount": amount,
                        "currency_id": move.currency_id.id,
                        "id": line.id,
                        "move_id": st_line.move_id.id,
                        "date": fields.Date.to_string(st_line.date),
                        "account_payment_id": False,
                        "ref": st_line.payment_ref or "",
                        "bank_label": st_line.journal_id.name,
                        "statement_line": True,
                    }
                )
            widget = {**widget, "move_id": move._origin.id, "content": content}
            move.invoice_outstanding_credits_debits_widget = widget


class CompleteAccountMoveLine(models.Model):
    _inherit = "account.move.line"

    is_suspense_line = fields.Boolean(
        string="Is Suspense Line",
        compute="_compute_is_suspense_line",
    )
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

    @api.depends("account_id", "journal_id.suspense_account_id")
    def _compute_is_suspense_line(self):
        for line in self:
            line.is_suspense_line = bool(
                line.journal_id.suspense_account_id
                and line.account_id == line.journal_id.suspense_account_id
            )

    @api.onchange("label")
    def _onchange_name_predictive(self):
        if self.env.context.get("disable_onchange_name_predictive"):
            return
        for line in self:
            label = line.label or ""
            product = line.product_id
            if product:
                lang = line.move_id._get_lang() if line.move_id else None
                product_name = product.with_context(lang=lang).display_name
                stripped = label
                if stripped.startswith(product_name):
                    stripped = stripped[len(product_name):]
                    if stripped.startswith("\n"):
                        stripped = stripped[1:]
                line.name = stripped
                continue
            if not label or line.display_type != "product":
                continue
            line.name = label
            if (
                line.partner_id
                and line.move_id
                and not line.move_id.name
                and not line.product_id
            ):
                line.account_id = self._predict_account_for_label(line, label)

    def _predict_account_for_label(self, line, label):
        """Predict an account from prior lines with the same partner and label."""
        if not label:
            return line.account_id
        if line.move_id.is_sale_document(include_receipts=True):
            account_types = ("income",)
        elif line.move_id.is_purchase_document(include_receipts=True):
            account_types = ("expense",)
        else:
            return line.account_id
        prior = self.env["account.move.line"].search(
            [
                ("parent_state", "=", "posted"),
                ("display_type", "=", "product"),
                ("partner_id", "=", line.partner_id.id),
                ("account_id.account_type", "in", account_types),
                ("name", "=", label),
            ],
            order="id desc",
            limit=1,
        )
        return prior.account_id or line.account_id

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
            susp = self.filtered("is_suspense_line")
            if susp and "account_id" not in vals:
                self = self - susp
                if not self:
                    return True
            elif susp and vals.get("account_id"):
                new_acc = int(vals["account_id"])
                unchanged = susp.filtered(lambda line: line.account_id.id == new_acc)
                if unchanged:
                    self = self - unchanged
                    if not self:
                        return True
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
        if self.is_suspense_line:
            return {"type": "ir.actions.act_window_close"}
        st_line = self.move_id.statement_line_ids[:1]
        if st_line and not st_line.move_id.inalterable_hash:
            st_line._rebuild_suspense_and_post(keep_other_lines=True)
        return {"type": "ir.actions.act_window_close"}

    def action_delete_reconciled_line(self):
        lines = self.exists()
        st_lines = lines.mapped("move_id.statement_line_ids")
        for st_line in st_lines:
            target_ids = lines.filtered(
                lambda line, sl=st_line: sl in line.move_id.statement_line_ids
            ).ids
            for line_id in target_ids:
                st_line.delete_reconciled_line(line_id)
        journals = st_lines.mapped("journal_id")
        ctx = {}
        if len(journals) == 1:
            ctx = {
                "default_journal_id": journals.id,
                "search_default_journal_id": journals.id,
            }
        if st_lines:
            return st_lines[:1]._action_open_bank_reconciliation_widget(
                default_context=ctx
            )
        return {"type": "ir.actions.client", "tag": "reload"}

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
            "context": {
                "active_ids": self.ids,
                "active_model": "account.move.line",
                "active_test": True,
            },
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
