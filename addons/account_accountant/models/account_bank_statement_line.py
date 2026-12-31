# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang


class CompleteBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    cron_last_check = fields.Datetime(string="Last Auto-Reconcile Check", copy=False)
    transaction_uuid = fields.Char(string="End-to-End Transaction UUID", index=True, copy=False)
    bank_statement_attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Statement Files",
        compute="_calc_bankrec_attachments",
    )
    statement_line_attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Transaction Files",
        compute="_calc_bankrec_attachments",
    )
    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="All Attachments",
        compute="_calc_bankrec_attachments",
    )
    has_attachments = fields.Boolean(
        string="Has Attachments",
        compute="_calc_bankrec_attachments",
    )
    has_invalid_analytics = fields.Boolean(
        string="Has Invalid Analytics",
        compute="_calc_bankrec_summary",
    )
    reconciled_lines_name = fields.Char(
        string="Matched Summary",
        compute="_calc_bankrec_summary",
    )
    allowed_reconcile_model_ids = fields.Many2many(
        "account.reconcile.model",
        string="Allowed Reconcile Models",
        compute="_calc_allowed_models",
    )
    reconcile_model_id = fields.Many2one(
        "account.reconcile.model",
        string="Reconciliation Model",
        store=False,
    )

    def _calc_bankrec_attachments(self):
        att_model = self.env["ir.attachment"]
        for line in self:
            stmt_atts = line.statement_id.attachment_ids if line.statement_id else att_model
            move_atts = att_model.search(
                [("res_model", "=", "account.move"), ("res_id", "=", line.move_id.id)]
            )
            reconciled_move_ids = set()
            for ml in line.move_id.line_ids:
                for pr in ml.matched_debit_ids:
                    reconciled_move_ids.add(pr.debit_move_id.move_id.id)
                for pr in ml.matched_credit_ids:
                    reconciled_move_ids.add(pr.credit_move_id.move_id.id)
            reconciled_move_ids.discard(line.move_id.id)
            extra_atts = (
                att_model.search(
                    [
                        ("res_model", "=", "account.move"),
                        ("res_id", "in", list(reconciled_move_ids)),
                    ]
                )
                if reconciled_move_ids
                else att_model
            )
            combined = move_atts | extra_atts | stmt_atts
            line.bank_statement_attachment_ids = stmt_atts
            line.statement_line_attachment_ids = move_atts
            line.attachment_ids = combined
            line.has_attachments = bool(combined)

    def _calc_bankrec_summary(self):
        for line in self:
            _liq, _susp, others = line._seek_for_lines()
            labels = []
            for ol in others:
                matched_moves = (
                    ol.matched_debit_ids.mapped("debit_move_id.move_id")
                    | ol.matched_credit_ids.mapped("credit_move_id.move_id")
                ) - line.move_id
                if matched_moves:
                    labels.append(", ".join(matched_moves.mapped("name")))
                elif ol.account_id:
                    labels.append(ol.account_id.display_name)
                elif ol.name:
                    labels.append(ol.name)
            line.reconciled_lines_name = " / ".join(dict.fromkeys(labels))
            line.has_invalid_analytics = False

    def _calc_allowed_models(self):
        rec_model = self.env["account.reconcile.model"]
        for line in self:
            models_ok = rec_model.search(
                [
                    ("company_id", "=", line.company_id.id),
                    ("active", "=", True),
                    "|",
                    ("match_journal_ids", "=", False),
                    ("match_journal_ids", "in", [line.journal_id.id]),
                ]
            )
            line.allowed_reconcile_model_ids = models_ok

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines:
            if not line.partner_id and line.account_number:
                partner = line._retrieve_partner()
                if partner:
                    line.set_partner_bank_statement_line(partner.id)
        return lines

    def write(self, vals):
        res = super().write(vals)
        if vals.get("partner_id") or vals.get("account_number"):
            self.invalidate_recordset(["sanitized_account_number"])
            for line in self:
                if not line.partner_id and line.account_number:
                    partner = line._retrieve_partner()
                    if partner:
                        line.set_partner_bank_statement_line(partner.id)
        return res

    def unlink(self):
        lines = self.exists()
        bank_accounts = lines._collect_statement_bank_accounts()
        res = super().unlink()
        bank_accounts._unlink_bank_accounts_if_unused()
        return res

    def _ensure_not_hashed(self):
        for line in self:
            if line.move_id.inalterable_hash:
                raise UserError(
                    _(
                        "Journal entry %s is cryptographically hashed and cannot be modified.",
                        line.move_id.display_name,
                    )
                )

    def _retrieve_partner(self):
        """Find an active partner from the statement line's account number, company-scoped."""
        self.ensure_one()
        if not self.sanitized_account_number:
            return self.env["res.partner"]
        banks = self.env["res.partner.bank"].search(
            [
                ("active", "=", True),
                ("sanitized_account_number", "=", self.sanitized_account_number),
            ]
        )
        partners = banks.mapped("partner_id")
        company = self.company_id
        partners = partners.filtered(
            lambda p: p.active and (not p.company_id or p.company_id == company)
        )
        return partners[:1]

    def _collect_statement_bank_accounts(self):
        candidates = self.env["res.partner.bank"]
        for line in self:
            if not line.sanitized_account_number or not line.partner_id:
                continue
            for bank in line.partner_id.bank_ids:
                if not bank.active:
                    continue
                if bank.sanitized_account_number == line.sanitized_account_number:
                    candidates |= bank
        return candidates

    def _unlink_unused_bank_account(self, statement_lines=None):
        """Delete partner bank accounts created for these statement lines when unused."""
        lines = statement_lines if statement_lines is not None else self
        lines = lines.exists()
        lines._collect_statement_bank_accounts()._unlink_bank_accounts_if_unused()

    def _rebuild_suspense_and_post(self, extra_line_cmds=None, keep_other_lines=True):
        """Safely edit move_id lines, maintain exact balancing suspense line, and re-post."""
        self.ensure_one()
        self._ensure_not_hashed()
        move = self.move_id
        was_posted = move.state == "posted"
        if was_posted:
            move.with_context(skip_account_move_synchronization=True).button_draft()

        liq, susp, others = self._seek_for_lines()
        if not liq:
            raise UserError(
                _("Bank transaction %s is missing its liquidity line.", move.display_name)
            )

        cmds = []
        if not keep_other_lines:
            for ol in others:
                cmds.append(Command.delete(ol.id))
        if extra_line_cmds:
            cmds.extend(extra_line_cmds)
        for sl in susp:
            cmds.append(Command.delete(sl.id))

        if cmds:
            move.with_context(
                skip_account_move_synchronization=True, check_move_validity=False
            ).write({"line_ids": cmds})

        # Compute residual balance after applying edits and add suspense line if non-zero
        move.invalidate_recordset(["line_ids"])
        net_balance = sum(move.line_ids.mapped("balance"))
        currency = self.company_id.currency_id
        if not currency.is_zero(net_balance):
            susp_acc = self.journal_id.suspense_account_id
            if not susp_acc:
                raise UserError(
                    _("Configure a Suspense Account on journal %s.", self.journal_id.display_name)
                )
            susp_vals = {
                "name": self.payment_ref or "/",
                "account_id": susp_acc.id,
                "partner_id": self.partner_id.id,
                "currency_id": currency.id,
                "amount_currency": -net_balance,
                "debit": -net_balance if net_balance < 0 else 0.0,
                "credit": net_balance if net_balance > 0 else 0.0,
            }
            move.with_context(
                skip_account_move_synchronization=True, check_move_validity=False
            ).write({"line_ids": [Command.create(susp_vals)]})

        if was_posted:
            move.with_context(skip_account_move_synchronization=True).action_post()
        self.invalidate_recordset(["is_reconciled", "amount_residual", "reconciled_lines_name"])
        if self.is_reconciled:
            self._recompute_liquidity_line_partner()
        return True

    def _recompute_liquidity_line_partner(self):
        """Set liquidity-line partner from counterparts when line is fully reconciled."""
        for line in self:
            if not line.is_reconciled:
                continue
            liq, _susp, others = line._seek_for_lines()
            if not liq or liq.partner_id:
                continue
            partners = others.mapped("partner_id")
            if len(partners) != 1:
                continue
            partner = partners[0]
            if partner.company_id and partner.company_id != line.company_id:
                continue
            if partner.company_id and partner.company_id not in line.env.companies:
                continue
            liq.with_context(
                skip_account_move_synchronization=True, skip_readonly_check=True
            ).write({"partner_id": partner.id})

    def set_partner_bank_statement_line(self, partner_id):
        """Assign or clear partner on statement line and its liquidity/suspense lines."""
        self._ensure_not_hashed()
        for line in self:
            liq, susp, others = line._seek_for_lines()
            if not partner_id and others:
                raise UserError(
                    _("Remove counterpart lines before clearing the transaction partner.")
                )
            pid = int(partner_id) if partner_id else False
            line.with_context(skip_account_move_synchronization=True).write({"partner_id": pid})
            line.move_id.with_context(
                skip_account_move_synchronization=True, skip_readonly_check=True
            ).write({"partner_id": pid})
            (liq | susp).with_context(
                skip_account_move_synchronization=True, skip_readonly_check=True
            ).write({"partner_id": pid})
        return True

    def set_account_bank_statement_line(
        self, account_id, tax_ids=None, label=None, partner_id=None, analytic_distribution=None
    ):
        """Offset remaining suspense balance with a counterpart line on account_id."""
        self._ensure_not_hashed()
        account = self.env["account.account"].browse(int(account_id))
        if not account.exists():
            raise UserError(_("Selected account does not exist."))
        for line in self:
            _liq, susp, _others = line._seek_for_lines()
            residual = sum(susp.mapped("balance"))
            currency = line.company_id.currency_id
            if currency.is_zero(residual):
                continue
            target_partner = int(partner_id) if partner_id else line.partner_id.id
            line_vals = {
                "name": label or line.payment_ref or account.display_name,
                "account_id": account.id,
                "partner_id": target_partner,
                "currency_id": currency.id,
                "amount_currency": residual,
                "debit": residual if residual > 0 else 0.0,
                "credit": -residual if residual < 0 else 0.0,
            }
            if tax_ids:
                line_vals["tax_ids"] = [Command.set(tax_ids)]
            if analytic_distribution:
                line_vals["analytic_distribution"] = analytic_distribution
            line._rebuild_suspense_and_post(
                extra_line_cmds=[Command.create(line_vals)], keep_other_lines=True
            )
            line.move_id.message_post(body=_("Matching done"), subtype_xmlid="mail.mt_note")
            if line.is_reconciled:
                line._recompute_liquidity_line_partner()
        return True

    def set_line_bank_statement_line(self, aml_ids):
        """Match statement line against one or more open receivable/payable journal items."""
        self.ensure_one()
        self._ensure_not_hashed()
        amls = (
            self.env["account.move.line"]
            .browse(aml_ids)
            .filtered(lambda m: not m.reconciled and m.parent_state == "posted")
        )
        if not amls:
            return False

        currency = self.company_id.currency_id
        _liq, susp, _others = self._seek_for_lines()
        remaining = sum(susp.mapped("balance"))
        if currency.is_zero(remaining):
            return True

        # Auto-assign partner if missing and matched lines agree on one partner
        partners = amls.mapped("partner_id")
        if not self.partner_id and len(partners) == 1:
            self.set_partner_bank_statement_line(partners.id)

        # Create one counterpart line per matched AML, capped to available suspense balance
        pair_specs = []
        cmds = []
        for aml in amls:
            if currency.is_zero(remaining):
                break
            open_bal = aml.amount_residual
            # Desired counterpart balance has opposite sign to open_bal (same sign as remaining)
            needed = -open_bal
            if remaining * needed > 0:
                alloc = needed if abs(needed) <= abs(remaining) else remaining
            else:
                alloc = needed
            remaining -= alloc
            vals = {
                "name": aml.move_id.ref or aml.move_id.name or aml.name or self.payment_ref,
                "account_id": aml.account_id.id,
                "partner_id": aml.partner_id.id or self.partner_id.id,
                "currency_id": currency.id,
                "amount_currency": alloc,
                "debit": alloc if alloc > 0 else 0.0,
                "credit": -alloc if alloc < 0 else 0.0,
            }
            cmds.append(Command.create(vals))
            pair_specs.append((aml, vals["account_id"], vals["name"], alloc))

        before_ids = set(self.move_id.line_ids.ids)
        self._rebuild_suspense_and_post(extra_line_cmds=cmds, keep_other_lines=True)

        new_lines = self.move_id.line_ids.filtered(
            lambda ml: (
                ml.id not in before_ids
                and ml.account_id != self.journal_id.suspense_account_id
                and ml.account_id != self.journal_id.default_account_id
            )
        )
        used = set()
        for aml, acc_id, _lbl, alloc in pair_specs:
            cand = new_lines.filtered(
                lambda nl, aid=acc_id, val=alloc: (
                    nl.id not in used
                    and nl.account_id.id == aid
                    and currency.is_zero(nl.balance - val)
                )
            )[:1]
            if cand and aml.account_id.reconcile:
                used.add(cand.id)
                (cand + aml).reconcile()

        self.move_id.message_post(body=_("Matching done"), subtype_xmlid="mail.mt_note")
        self.invalidate_recordset(["is_reconciled", "amount_residual", "reconciled_lines_name"])
        if self.is_reconciled:
            self._recompute_liquidity_line_partner()
        return True

    def delete_reconciled_line(self, line_id):
        """Remove a counterpart line, unreconciling matched items and restoring suspense."""
        self.ensure_one()
        self._ensure_not_hashed()
        target = self.move_id.line_ids.filtered(lambda ml: ml.id == int(line_id))
        if not target:
            return False
        target.remove_move_reconcile()
        self._rebuild_suspense_and_post(
            extra_line_cmds=[Command.delete(target.id)], keep_other_lines=True
        )
        return True

    def action_undo_reconciliation(self):
        """Unreconcile all matched items on selected statement lines and restore suspense."""
        self._ensure_not_hashed()
        for line in self:
            _liq, _susp, others = line._seek_for_lines()
            if others:
                others.remove_move_reconcile()
                line._rebuild_suspense_and_post(keep_other_lines=False)
                line.move_id.message_post(
                    body=_("Reconciliation undone"), subtype_xmlid="mail.mt_note"
                )
        self._unlink_unused_bank_account()
        return True

    def edit_reconcile_line(self, line_id, focus_field=None):
        """Open the Edit Line modal for a counterpart journal item."""
        self.ensure_one()
        view = self.env.ref("account_accountant.view_bank_rec_edit_line")
        ctx = {
            "bank_rec_statement_line_id": self.id,
            "bank_rec_edit_line": True,
        }
        if focus_field:
            ctx["bank_rec_focus_field"] = focus_field
        return {
            "type": "ir.actions.act_window",
            "name": _("Edit Line"),
            "res_model": "account.move.line",
            "res_id": int(line_id),
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": ctx,
        }

    def delete_statement_line(self):
        self._ensure_not_hashed()
        self.action_undo_reconciliation()
        self.unlink()
        return True

    def action_button_draft(self):
        return self.action_undo_reconciliation()

    def action_save_close(self):
        return {"type": "ir.actions.act_window_close"}

    def action_save_new(self):
        return {"type": "ir.actions.client", "tag": "bank_rec_reload_reconciled_lines"}

    def action_download_attachments(self):
        self.ensure_one()
        att = self.attachment_ids[:1]
        if not att:
            return False
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{att.id}?download=true",
            "target": "self",
        }

    def action_schedule_activity(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Schedule Activity"),
            "res_model": "mail.activity",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": "account.move",
                "default_res_id": self.move_id.id,
            },
        }

    def create_document_from_attachment(self, attachment_ids):
        self.ensure_one()
        move_type = "in_invoice" if self.amount < 0 else "out_refund"
        journal = self.env["account.journal"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type", "=", "purchase" if move_type == "in_invoice" else "sale"),
            ],
            limit=1,
        )
        bill = self.env["account.move"].create(
            {
                "move_type": move_type,
                "journal_id": journal.id if journal else False,
                "partner_id": self.partner_id.id,
                "invoice_date": self.date,
                "ref": self.payment_ref,
            }
        )
        if attachment_ids:
            self.env["ir.attachment"].browse(attachment_ids).write(
                {"res_model": "account.move", "res_id": bill.id}
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Vendor Bill") if move_type == "in_invoice" else _("Credit Note"),
            "res_model": "account.move",
            "res_id": bill.id,
            "view_mode": "form",
        }

    @api.model
    def _action_open_bank_reconciliation_widget(
        self, default_context=None, extra_domain=None, name=None
    ):
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account_accountant.action_bank_statement_line_transactions_kanban"
        )
        if name:
            action["name"] = name
        ctx = dict(default_context or {})
        action["context"] = ctx
        if extra_domain:
            action["domain"] = extra_domain
        return action

    def action_open_recon_st_line(self):
        self.ensure_one()
        return self._action_open_bank_reconciliation_widget(
            default_context={
                "default_journal_id": self.journal_id.id,
                "search_default_journal_id": self.journal_id.id,
                "active_st_line_id": self.id,
            }
        )

    def _find_open_items_for_line(self, partner=None, exact_amount_only=False):
        self.ensure_one()
        dom = [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
            ("amount_residual", "!=", 0.0),
        ]
        if partner:
            dom.append(("partner_id", "=", partner.id))
        if self.amount > 0:
            dom.append(("amount_residual", ">", 0.0))
        elif self.amount < 0:
            dom.append(("amount_residual", "<", 0.0))
        candidates = self.env["account.move.line"].search(dom, limit=100)
        if exact_amount_only:
            cur = self.company_id.currency_id
            target_res = self.amount
            candidates = candidates.filtered(lambda a: cur.is_zero(a.amount_residual - target_res))
        return candidates

    @api.model
    def get_bank_rec_card_data(self, line_ids):
        """Batch RPC returning rich reconciliation metadata for Kanban cards."""
        lines = self.browse(line_ids).exists()
        is_bookkeeper = self.env.user.has_group("account.group_account_user")
        batch_info = self._get_batch_suggestion_info(lines)
        models_per_line = self.env[
            "account.reconcile.model"
        ].get_available_reconcile_model_per_statement_line(lines.ids)
        result = {}
        for line in lines:
            _liq, susp, others = line._seek_for_lines()
            currency = line.currency_id or line.company_id.currency_id
            comp_cur = line.company_id.currency_id
            suspense_bal = sum(susp.mapped("balance"))
            counterparts = []
            all_other_lines = others | susp
            for ol in all_other_lines:
                matched_moves = (
                    ol.matched_debit_ids.mapped("debit_move_id.move_id")
                    | ol.matched_credit_ids.mapped("credit_move_id.move_id")
                ) - line.move_id
                m_move = matched_moves[:1]
                doc_label = m_move.name if m_move else ""
                doc_sub = (
                    f"({m_move.ref})"
                    if (m_move and m_move.ref and m_move.ref != m_move.name)
                    else ""
                )
                counterparts.append(
                    {
                        "id": ol.id,
                        "account_id": ol.account_id.id,
                        "account_name": ol.account_id.display_name,
                        "partner_id": ol.partner_id.id or False,
                        "partner_name": ol.partner_id.display_name if ol.partner_id else "",
                        "name": ol.name or "",
                        "balance": ol.balance,
                        "balance_fmt": formatLang(self.env, abs(ol.balance), currency_obj=comp_cur),
                        "signed_balance_fmt": formatLang(
                            self.env, ol.balance, currency_obj=comp_cur
                        ),
                        "tax_names": ol.tax_ids.mapped("name"),
                        "reconciled_move_id": m_move.id if m_move else False,
                        "reconciled_move_name": doc_label,
                        "reconciled_move_ref": doc_sub,
                        "is_partial": bool(m_move and not comp_cur.is_zero(m_move.amount_residual)),
                        "is_suspense": bool(
                            line.journal_id.suspense_account_id
                            and ol.account_id == line.journal_id.suspense_account_id
                        ),
                        "analytic_distribution": ol.analytic_distribution or {},
                    }
                )

            open_count = 0
            has_amount_hint = False
            if not line.is_reconciled:
                if line.partner_id:
                    open_count = len(line._find_open_items_for_line(partner=line.partner_id))
                else:
                    has_amount_hint = bool(
                        line._find_open_items_for_line(partner=None, exact_amount_only=True)
                    )

            stmt = line.statement_id
            stmt_range = ""
            if stmt and stmt.line_ids:
                dates = sorted(d for d in stmt.line_ids.mapped("date") if d)
                if dates:
                    stmt_range = f"{dates[0].strftime('%m/%d')} - {dates[-1].strftime('%m/%d')}"

            avail_models = models_per_line.get(line.id, [])
            suggested = next((m for m in avail_models if m.get("proposed")), False)
            manual_models = [m for m in avail_models if m.get("trigger") == "manual"]

            # Primary PDF/image attachment for previewer
            atts = line.attachment_ids
            pdf_att = atts.filtered(lambda a: (a.mimetype or "").startswith("application/pdf"))[:1]
            main_att = pdf_att or atts[:1]

            result[line.id] = {
                "id": line.id,
                "move_id": line.move_id.id,
                "move_name": line.move_id.name,
                "date": line.date.strftime("%b %d") if line.date else "",
                "date_iso": line.date.isoformat() if line.date else "",
                "payment_ref": line.payment_ref or "",
                "partner_id": line.partner_id.id or False,
                "partner_name": line.partner_id.display_name if line.partner_id else "",
                "raw_partner_name": line.partner_name or "",
                "amount": line.amount,
                "amount_fmt": formatLang(self.env, line.amount, currency_obj=currency),
                "is_negative": line.amount < 0,
                "currency_id": currency.id,
                "currency_symbol": currency.symbol,
                "is_reconciled": line.is_reconciled,
                "suspense_balance": suspense_bal,
                "suspense_balance_fmt": formatLang(
                    self.env, suspense_bal, currency_obj=comp_cur
                ),
                "suspense_account_name": (
                    susp[:1].account_id.display_name if susp else ""
                ),
                "suspense_line_id": susp[:1].id if susp else False,
                "suspense_line": (
                    {
                        "id": susp[0].id,
                        "account_name": susp[0].account_id.display_name,
                        "balance_fmt": formatLang(
                            self.env, abs(susp[0].balance), currency_obj=comp_cur
                        ),
                        "is_suspense": True,
                    }
                    if susp
                    else False
                ),
                "review_state": line.move_id.review_state or "no_review",
                "can_review": is_bookkeeper and line.move_id.review_state in ("todo", "anomaly"),
                "is_hashed": bool(line.move_id.inalterable_hash),
                "has_attachments": line.has_attachments,
                "attachment_count": len(atts),
                "main_attachment_id": main_att.id if main_att else False,
                "main_attachment_name": main_att.name if main_att else "",
                "main_attachment_mimetype": main_att.mimetype if main_att else "",
                "activity_state": line.move_id.activity_state or False,
                "reconciled_lines_name": line.reconciled_lines_name or "",
                "counterpart_lines": counterparts,
                "open_item_count": open_count,
                "has_amount_suggestion": has_amount_hint,
                "suggested_model": suggested,
                "manual_models": manual_models,
                "statement_id": stmt.id if stmt else False,
                "statement_name": stmt.name if stmt else "",
                "statement_date_range": stmt_range,
                "statement_balance_end_fmt": (
                    formatLang(self.env, stmt.balance_end_real, currency_obj=currency)
                    if stmt
                    else ""
                ),
                "statement_valid": stmt.is_valid if stmt else True,
                "statement_complete": stmt.is_complete if stmt else True,
                "statement_problem": stmt.problem_description if stmt else "",
                "batch_count": batch_info.get(line.journal_id.id, {}).get("batch_count", 0),
                "suggested_batch_ids": batch_info.get(line.journal_id.id, {})
                .get("suggested", {})
                .get(line.id, []),
                "suggested_batch_count": len(
                    batch_info.get(line.journal_id.id, {}).get("suggested", {}).get(line.id, [])
                ),
            }
        return result

    @api.model
    def _get_batch_suggestion_info(self, lines):
        if "account.batch.payment" not in self.env:
            return {}
        batch_model = self.env["account.batch.payment"]
        journals = lines.mapped("journal_id")
        result = {}
        for journal in journals:
            open_count = batch_model.search_count(
                [("journal_id", "=", journal.id), ("state", "in", ("draft", "sent"))]
            )
            sent_batches = batch_model.search(
                [("journal_id", "=", journal.id), ("state", "=", "sent")],
                limit=25,
            )
            suggested = {}
            journal_lines = lines.filtered(lambda line, j=journal: line.journal_id == j)
            for line in journal_lines:
                line_currency = line.foreign_currency_id or line.currency_id
                line_amount = line.amount_currency if line.foreign_currency_id else line.amount
                matches = []
                for batch in sent_batches:
                    if batch.currency_id != line_currency:
                        continue
                    residual = batch.amount_residual_currency
                    if line_currency.compare_amounts(residual, line_amount) == 0:
                        matches.append(batch.id)
                suggested[line.id] = matches
            result[journal.id] = {"batch_count": open_count, "suggested": suggested}
        return result

    @api.model
    def get_open_items_for_dialog(self, line_id, search_text="", partner_id=None, limit=80):
        """Return candidate open receivable/payable items sorted with exact matches first."""
        st_line = self.browse(int(line_id))
        if not st_line.exists():
            return {"line": {}, "items": []}
        comp_cur = st_line.company_id.currency_id
        _liq, susp, _others = st_line._seek_for_lines()
        remaining = sum(susp.mapped("balance"))
        dom = [
            ("company_id", "=", st_line.company_id.id),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
            ("amount_residual", "!=", 0.0),
        ]
        if partner_id:
            dom.append(("partner_id", "=", int(partner_id)))
        if search_text:
            term = search_text.strip()
            dom += [
                "|",
                "|",
                "|",
                ("move_id.name", "ilike", term),
                ("name", "ilike", term),
                ("partner_id.name", "ilike", term),
                ("move_id.ref", "ilike", term),
            ]
        amls = self.env["account.move.line"].search(dom, order="date desc, id desc", limit=limit)
        target = -remaining
        rows = []
        for aml in amls:
            exact = comp_cur.is_zero(aml.amount_residual - target)
            rows.append(
                {
                    "id": aml.id,
                    "move_id": aml.move_id.id,
                    "date": aml.date.strftime("%b %-d") if aml.date else "",
                    "move_name": aml.move_id.name or "",
                    "partner_id": aml.partner_id.id or False,
                    "partner_name": aml.partner_id.display_name if aml.partner_id else "",
                    "name": aml.move_id.ref or aml.name or aml.move_id.name or "",
                    "account_name": aml.account_id.display_name,
                    "amount_residual": aml.amount_residual,
                    "amount_residual_fmt": formatLang(
                        self.env, aml.amount_residual, currency_obj=comp_cur
                    ),
                    "exact": exact,
                }
            )
        rows.sort(key=lambda r: (0 if r["exact"] else 1, -abs(r["amount_residual"])))
        return {
            "line": {
                "id": st_line.id,
                "date": st_line.date.strftime("%b %d") if st_line.date else "",
                "payment_ref": st_line.payment_ref or "",
                "partner_id": st_line.partner_id.id or False,
                "partner_name": st_line.partner_id.display_name if st_line.partner_id else "",
                "remaining": remaining,
                "remaining_fmt": formatLang(self.env, remaining, currency_obj=comp_cur),
                "currency_symbol": comp_cur.symbol,
                "currency_position": comp_cur.position,
                "currency_digits": comp_cur.decimal_places,
            },
            "items": rows,
        }

    def _try_auto_reconcile_statement_lines(self):
        """5-stage priority automated reconciliation engine (R7)."""
        reconciled_count = 0
        rec_model = self.env["account.reconcile.model"]
        now = fields.Datetime.now()
        for line in self:
            if line.is_reconciled or line.move_id.state != "posted":
                continue
            line.cron_last_check = now
            # Stage 1: Partner mapping rules
            if not line.partner_id:
                mapping_models = rec_model.search(
                    [
                        ("company_id", "=", line.company_id.id),
                        ("mapped_partner_id", "!=", False),
                    ]
                )
                for mm in mapping_models:
                    if mm._line_matches_conditions(line):
                        line.set_partner_bank_statement_line(mm.mapped_partner_id.id)
                        break

            # Stage 2: Open items matching a reference word or unique partner item
            matched = False
            by_ref = line._match_accounts_query(line)
            if by_ref:
                line.set_line_bank_statement_line(by_ref.ids)
                matched = line.is_reconciled
            if not matched and line.partner_id:
                open_items = line._get_open_items_for_auto_match(partner=line.partner_id)
                if len(open_items) == 1:
                    amounts = line.company_id.currency_id.compare_amounts(
                        open_items.amount_residual, line.amount
                    )
                    if amounts == 0:
                        line.set_line_bank_statement_line(open_items.ids)
                        matched = line.is_reconciled

            # Stage 3: Auto-reconcile models
            if not matched:
                if rec_model._apply_reconcile_models(line):
                    matched = True

            if matched:
                reconciled_count += 1
        return reconciled_count

    def _get_open_items_for_auto_match(self, partner=None):
        self.ensure_one()
        dom = [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
            ("amount_residual", "!=", 0.0),
        ]
        if partner:
            dom.append(("partner_id", "=", partner.id))
        if self.amount > 0:
            dom.append(("amount_residual", ">", 0.0))
        elif self.amount < 0:
            dom.append(("amount_residual", "<", 0.0))
        return self.env["account.move.line"].search(dom, limit=100)

    @api.model
    def _match_accounts_query(self, line):
        """Return the open move lines that can auto-match this statement line."""
        ref = (line.payment_ref or "").strip()
        if not ref:
            return line.env["account.move.line"]
        words = {
            w.strip(".,;:!?()[]{}'\"").lower()
            for w in re.split(r"[\s,;/|]+", ref)
        }
        words = {w for w in words if len(w) >= 3 and not w.isdigit()}
        if not words:
            return line.env["account.move.line"]
        # Exclude words containing or contained in another pending word.
        overlapping = {
            w
            for w in words
            if any(
                other != w and (w in other or other in w)
                for other in words
            )
        }
        words = words - overlapping
        if not words:
            return line.env["account.move.line"]
        candidates = line._get_open_items_for_auto_match()
        matching = candidates.filtered(
            lambda a: any(
                w in (" ".join(filter(None, [a.name, a.move_id.name, a.move_id.ref])) or "").lower()
                for w in words
            )
        )
        if line.partner_id:
            partner_items = matching.filtered(lambda a: a.partner_id == line.partner_id)
            if len(partner_items) == 1:
                return partner_items
            if len(matching) == 1:
                return matching
            return line.env["account.move.line"]
        return matching if len(matching) == 1 else line.env["account.move.line"]

    def _match_reference_open_items(self, partner=None):
        self.ensure_one()
        ref = (self.payment_ref or "").strip()
        if not ref:
            return self.env["account.move.line"]
        words = {
            w.strip(".,;:!?()[]{}'\"").lower()
            for w in re.split(r"[\s,;/|]+", ref)
        }
        words = {w for w in words if len(w) >= 3 and not w.isdigit()}
        if not words:
            return self.env["account.move.line"]
        candidates = self._get_open_items_for_auto_match(partner=partner)
        return candidates.filtered(
            lambda a: any(
                w in (" ".join(filter(None, [a.name, a.move_id.name, a.move_id.ref])) or "").lower()
                for w in words
            )
        )

    def _prepare_auto_reconcile_model(self, reconcile_model):
        """Shorten the auto-created rule label only on single-account rules."""
        self.ensure_one()
        lines = reconcile_model.line_ids
        if len(lines) != 1 or not lines.account_id:
            return reconcile_model
        _liq, _susp, others = self._seek_for_lines()
        if lines.account_id not in others.account_id:
            return reconcile_model
        ref = (self.payment_ref or "").strip()
        label = (lines.label or "").strip()
        if ref and label:
            best = ""
            ref_low = ref.lower()
            label_low = label.lower()
            for start in range(len(label)):
                for end in range(len(label), start, -1):
                    candidate = label_low[start:end]
                    if candidate in ref_low and len(candidate) > len(best):
                        best = candidate
            if best:
                start = label_low.find(best)
                lines.write({"label": label[start:start + len(best)]})
        return reconcile_model

    def _process_match_accounts_query_results(self, candidates):
        self.ensure_one()
        if not candidates:
            return False
        self.set_line_bank_statement_line(candidates.ids)
        return self.is_reconciled

    @api.model
    def _cron_try_auto_reconcile_statement_lines(self, batch_size=100):
        pending = self.search(
            [
                ("is_reconciled", "=", False),
                ("move_id.state", "=", "posted"),
            ],
            order="cron_last_check asc nulls first, id desc",
            limit=batch_size,
        )
        if not pending:
            return 0
        return pending._try_auto_reconcile_statement_lines()

    @api.model
    def _build_minimal_pdf_bytes(self, title, body_lines):
        """Generate a clean valid single-page PDF 1.4 document for demo attachments."""

        def safe(s):
            return (s or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

        cmds = ["BT", "/F1 16 Tf", "50 750 Td", f"({safe(title)}) Tj", "/F1 11 Tf", "0 -28 Td"]
        for line in body_lines:
            cmds.append(f"({safe(line)}) Tj")
            cmds.append("0 -18 Td")
        cmds.append("ET")
        stream = "\n".join(cmds).encode("latin-1", "replace")
        objs = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            (
                b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
            ),
            b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
            (
                f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
                + stream
                + b"\nendstream endobj\n"
            ),
        ]
        out = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objs:
            offsets.append(len(out))
            out.extend(obj)
        xref_pos = len(out)
        out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        trailer = f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
        out.extend(trailer.encode("ascii"))
        return bytes(out)

    @api.model
    def _seed_bank_matching_demo(self):
        """Populate realistic Bank Matching demo entries on the company's primary Bank journal."""
        bank_journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.env.company.id)], limit=1
        )
        if not bank_journal or not bank_journal.default_account_id:
            return False
        if self.search_count(
            [("journal_id", "=", bank_journal.id), ("payment_ref", "ilike", "DEMO-BM")]
        ):
            return False

        sale_journal = self.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", self.env.company.id)], limit=1
        )
        purchase_journal = self.env["account.journal"].search(
            [("type", "=", "purchase"), ("company_id", "=", self.env.company.id)], limit=1
        )
        expense_acc = self.env["account.account"].search(
            [("account_type", "=", "expense"), ("company_ids", "in", [self.env.company.id])],
            limit=1,
        )
        income_acc = self.env["account.account"].search(
            [("account_type", "=", "income"), ("company_ids", "in", [self.env.company.id])],
            limit=1,
        )
        if not (sale_journal and purchase_journal and expense_acc and income_acc):
            return False

        # If Community demo already seeded a statement with lines on this journal,
        # attach a PDF to that statement and enrich its lines instead of duplicating.
        existing_lines = self.search([("journal_id", "=", bank_journal.id)])
        existing_stmts = existing_lines.mapped("statement_id")
        if existing_lines and existing_stmts:
            stmt = existing_stmts[:1]
            if not stmt.attachment_ids:
                stmt_pdf = self._build_minimal_pdf_bytes(
                    "Bank Statement",
                    [
                        f"Account: {bank_journal.name}",
                        f"Statement: {stmt.name}",
                        f"Starting Balance: {stmt.balance_start:,.2f}",
                        f"Ending Balance: {stmt.balance_end_real:,.2f}",
                    ],
                )
                stmt_att = self.env["ir.attachment"].create(
                    {
                        "name": "bank_statement_summary.pdf",
                        "type": "binary",
                        "raw": stmt_pdf,
                        "mimetype": "application/pdf",
                        "res_model": "account.bank.statement",
                        "res_id": stmt.id,
                    }
                )
                stmt.write({"attachment_ids": [Command.link(stmt_att.id)]})
            # Reconcile first negative office rent line and mark To Review
            rent_cand = existing_lines.filtered(
                lambda s: (
                    not s.is_reconciled and s.amount < 0 and "rent" in (s.payment_ref or "").lower()
                )
            )[:1]
            if rent_cand:
                rent_cand.set_account_bank_statement_line(
                    expense_acc.id, label=rent_cand.payment_ref
                )
                rent_cand.move_id.write({"review_state": "todo"})
            # Reconcile vendor bill line if matching bill exists, and attach a PDF
            bill_cand = existing_lines.filtered(
                lambda s: not s.is_reconciled and s.partner_id and s.amount < 0
            )[:1]
            if bill_cand:
                open_pay = bill_cand._find_open_items_for_line(partner=bill_cand.partner_id)[:1]
                if open_pay:
                    bill_cand.set_line_bank_statement_line(open_pay.ids)
                    bill_pdf = self._build_minimal_pdf_bytes(
                        f"Supplier Invoice - {bill_cand.partner_id.name}",
                        [
                            f"Reference: {open_pay.move_id.name}",
                            f"Date: {bill_cand.date}",
                            f"Amount: {abs(bill_cand.amount):,.2f}",
                        ],
                    )
                    self.env["ir.attachment"].create(
                        {
                            "name": "in_invoice_supplier.pdf",
                            "type": "binary",
                            "raw": bill_pdf,
                            "mimetype": "application/pdf",
                            "res_model": "account.move",
                            "res_id": bill_cand.move_id.id,
                        }
                    )
            # Ensure an exact-amount open customer invoice exists for suggestion dot demo
            amt_cand = existing_lines.filtered(
                lambda s: not s.is_reconciled and not s.partner_id and s.amount > 1500.0
            )[:1]
            if amt_cand and not amt_cand._find_open_items_for_line(
                partner=None, exact_amount_only=True
            ):
                sugg_partner = self.env["res.partner"].search(
                    [("name", "ilike", "Wood")], limit=1
                ) or self.env["res.partner"].search([("is_company", "=", True)], limit=1)
                if sugg_partner:
                    sugg_inv = self.env["account.move"].create(
                        {
                            "move_type": "out_invoice",
                            "journal_id": sale_journal.id,
                            "partner_id": sugg_partner.id,
                            "invoice_date": amt_cand.date or fields.Date.context_today(self),
                            "invoice_line_ids": [
                                Command.create(
                                    {
                                        "name": "Invoice #5 Settlement",
                                        "account_id": income_acc.id,
                                        "quantity": 1,
                                        "price_unit": amt_cand.amount,
                                        "tax_ids": [Command.clear()],
                                    }
                                )
                            ],
                        }
                    )
                    sugg_inv.action_post()
            return True

        partner_cust = self.env["res.partner"].create({"name": "Northstar Lighting Co."})
        partner_vend = self.env["res.partner"].create({"name": "Harbor Furnishings Ltd."})
        partner_open = self.env["res.partner"].create({"name": "Timbercraft Supply"})

        today = fields.Date.context_today(self)
        prev_month = fields.Date.subtract(today, months=1)
        prev_early = fields.Date.subtract(prev_month, days=10)

        # Open customer invoice for Reconcile [1] demo
        inv_open = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": sale_journal.id,
                "partner_id": partner_cust.id,
                "invoice_date": today,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Architectural LED Fixtures",
                            "account_id": income_acc.id,
                            "quantity": 1,
                            "price_unit": 750.0,
                        }
                    )
                ],
            }
        )
        inv_open.action_post()

        # Open $2,000 customer invoice for green suggestion dot demo
        inv_suggest = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": sale_journal.id,
                "partner_id": partner_open.id,
                "invoice_date": prev_early,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Custom Oak Millwork Retainer",
                            "account_id": income_acc.id,
                            "quantity": 1,
                            "price_unit": 2000.0,
                        }
                    )
                ],
            }
        )
        inv_suggest.action_post()

        # Vendor bill to be reconciled against -$622.27 statement line
        vend_bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "journal_id": purchase_journal.id,
                "partner_id": partner_vend.id,
                "invoice_date": today,
                "ref": "INV-HF-0057",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Conference Tables Batch",
                            "account_id": expense_acc.id,
                            "quantity": 1,
                            "price_unit": 622.27,
                        }
                    )
                ],
            }
        )
        vend_bill.action_post()

        # Statement with 3 historical lines + PDF attachment
        stmt_pdf = self._build_minimal_pdf_bytes(
            "Bank Statement",
            [
                f"Account: {bank_journal.name}",
                f"Period: {prev_early} to {prev_month}",
                "Ending Balance: 6,678.00",
                "--------------------------------------------------",
                f"{prev_early}  Timbercraft Retainer Transfer     +2,000.00",
                f"{prev_month}  Office Space Lease                  -850.00",
                f"{prev_month}  Timbercraft Batch Settlement      +1,275.00",
            ],
        )
        stmt = self.env["account.bank.statement"].create(
            {
                "name": f"Bank - {prev_month.isoformat()}",
                "balance_start": 4253.0,
                "balance_end_real": 6678.0,
            }
        )
        stmt_att = self.env["ir.attachment"].create(
            {
                "name": "bank_statement_summary.pdf",
                "type": "binary",
                "raw": stmt_pdf,
                "mimetype": "application/pdf",
                "res_model": "account.bank.statement",
                "res_id": stmt.id,
            }
        )
        stmt.write({"attachment_ids": [Command.set([stmt_att.id])]})

        self.create(
            [
                {
                    "journal_id": bank_journal.id,
                    "statement_id": stmt.id,
                    "date": prev_early,
                    "payment_ref": "DEMO-BM Timbercraft Retainer Transfer",
                    "amount": 2000.0,
                },
                {
                    "journal_id": bank_journal.id,
                    "statement_id": stmt.id,
                    "date": prev_month,
                    "payment_ref": "Office Space Lease",
                    "amount": -850.0,
                },
                {
                    "journal_id": bank_journal.id,
                    "statement_id": stmt.id,
                    "date": prev_month,
                    "payment_ref": "Timbercraft Batch Settlement",
                    "amount": 1275.0,
                },
            ]
        )

        # Reconciled vendor bill line with attached bill PDF
        bill_line = self.create(
            {
                "journal_id": bank_journal.id,
                "date": today,
                "partner_id": partner_vend.id,
                "payment_ref": "BILL-HF-2026-0001",
                "amount": -622.27,
            }
        )
        payable_aml = vend_bill.line_ids.filtered(
            lambda ml: ml.account_id.account_type == "liability_payable"
        )[:1]
        if payable_aml:
            bill_line.set_line_bank_statement_line(payable_aml.ids)
        bill_pdf = self._build_minimal_pdf_bytes(
            "Supplier Invoice - Harbor Furnishings Ltd.",
            [
                f"Reference: {vend_bill.name} (INV-HF-0057)",
                f"Date: {today}",
                "Description: Conference Tables Batch",
                "Total Due: 622.27",
            ],
        )
        self.env["ir.attachment"].create(
            {
                "name": "in_invoice_harbor_furnishings.pdf",
                "type": "binary",
                "raw": bill_pdf,
                "mimetype": "application/pdf",
                "res_model": "account.move",
                "res_id": bill_line.move_id.id,
            }
        )

        # Reconciled expense line flagged To Review
        rent_line = self.create(
            {
                "journal_id": bank_journal.id,
                "date": today,
                "payment_ref": "Office rent",
                "amount": -850.0,
            }
        )
        rent_line.set_account_bank_statement_line(expense_acc.id, label="Office rent")
        rent_line.move_id.write({"review_state": "todo"})

        # Unreconciled lines for Kanban showcase
        self.create(
            [
                {
                    "journal_id": bank_journal.id,
                    "date": today,
                    "payment_ref": "Timbercraft Deposit Prepayment",
                    "amount": 650.0,
                },
                {
                    "journal_id": bank_journal.id,
                    "date": today,
                    "payment_ref": "Prior Year Interest Credit",
                    "amount": 102.78,
                },
                {
                    "journal_id": bank_journal.id,
                    "date": today,
                    "partner_id": partner_cust.id,
                    "payment_ref": inv_open.name,
                    "amount": 738.75,
                },
                {
                    "journal_id": bank_journal.id,
                    "date": today,
                    "payment_ref": "Wire Ref 9415116318 Net Settlement",
                    "amount": 96.67,
                },
            ]
        )

        # Manual Reconcile Model for dropdown showcase
        self.env["account.reconcile.model"].create(
            {
                "name": "Bank Service Fees",
                "rule_type": "reco_model",
                "trigger": "manual",
                "line_ids": [
                    Command.create(
                        {
                            "account_id": expense_acc.id,
                            "amount_type": "percentage",
                            "amount_string": "100",
                            "label": "Bank Service Fee",
                        }
                    )
                ],
            }
        )
        return True
