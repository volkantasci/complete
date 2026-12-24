# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import api, fields, models


class CompleteAccountReconcileModel(models.Model):
    _inherit = "account.reconcile.model"

    created_automatically = fields.Boolean(string="Auto-Created Rule", default=False, copy=False)
    is_asking_for_autopost = fields.Boolean(string="Prompt Auto-Post", default=False, copy=False)
    use_count = fields.Integer(string="Times Applied", default=0, copy=False)

    def _line_matches_conditions(self, st_line):
        self.ensure_one()
        if self.match_journal_ids and st_line.journal_id not in self.match_journal_ids:
            return False
        if self.match_partner_ids and st_line.partner_id not in self.match_partner_ids:
            return False
        amt = abs(st_line.amount)
        if self.match_amount == "lower" and amt > self.match_amount_min:
            return False
        if self.match_amount == "greater" and amt < self.match_amount_min:
            return False
        if self.match_amount == "between" and not (
            self.match_amount_min <= amt <= self.match_amount_max
        ):
            return False
        haystack = " ".join(
            p for p in (st_line.payment_ref, st_line.narration, st_line.partner_name) if p
        )
        param = (self.match_label_param or "").strip()
        if self.match_label == "contains" and param:
            if param.lower() not in haystack.lower():
                return False
        elif self.match_label == "not_contains" and param:
            if param.lower() in haystack.lower():
                return False
        elif self.match_label == "match_regex" and param:
            try:
                if not re.search(param, haystack):
                    return False
            except re.error:
                return False
        return True

    @api.model
    def get_available_reconcile_model_per_statement_line(self, st_line_ids):
        lines = self.env["account.bank.statement.line"].browse(st_line_ids).exists()
        all_models = self.search([("active", "=", True)], order="sequence asc, id asc")
        out = {}
        for line in lines:
            matches = []
            for mod in all_models:
                if mod.company_id != line.company_id:
                    continue
                if mod.match_journal_ids and line.journal_id not in mod.match_journal_ids:
                    continue
                matched = mod._line_matches_conditions(line)
                if matched or mod.trigger == "manual":
                    matches.append(
                        {
                            "id": mod.id,
                            "name": mod.name,
                            "trigger": mod.trigger,
                            "proposed": bool(matched and mod.can_be_proposed and mod.line_ids),
                        }
                    )
            out[line.id] = matches
        return out

    def trigger_reconciliation_model(self, st_line_ids):
        self.ensure_one()
        lines = self.env["account.bank.statement.line"].browse(st_line_ids).exists()
        applied = 0
        for line in lines:
            if line.is_reconciled or not self.line_ids:
                continue
            for mline in self.line_ids:
                if not mline.account_id:
                    continue
                line.set_account_bank_statement_line(
                    mline.account_id.id,
                    tax_ids=mline.tax_ids.ids,
                    label=mline.label or line.payment_ref or self.name,
                    partner_id=mline.partner_id.id or line.partner_id.id,
                    analytic_distribution=mline.analytic_distribution,
                )
            applied += 1
        if applied:
            new_count = self.use_count + applied
            vals = {"use_count": new_count}
            if self.created_automatically and self.trigger == "manual" and new_count >= 3:
                vals["is_asking_for_autopost"] = True
            self.write(vals)
            if self.created_automatically:
                for line in lines:
                    line._prepare_auto_reconcile_model(self)
            lines._recompute_liquidity_line_partner()
        return applied

    @api.model
    def _apply_reconcile_models(self, st_line):
        auto_models = self.search(
            [
                ("company_id", "=", st_line.company_id.id),
                ("active", "=", True),
                ("trigger", "=", "auto_reconcile"),
                ("line_ids", "!=", False),
            ],
            order="sequence asc, id asc",
        )
        for mod in auto_models:
            if mod._line_matches_conditions(st_line):
                if mod.rule_type == "matching_rule":
                    if mod._apply_matching_rule(st_line):
                        return True
                else:
                    mod.trigger_reconciliation_model([st_line.id])
                    return True
        return False

    def _apply_matching_rule(self, st_line):
        self.ensure_one()
        target = abs(st_line.amount)
        tolerance = (
            target * (self.payment_tolerance / 100.0)
            if self.payment_tolerance_type == "percentage"
            else self.payment_tolerance
        )
        candidates = st_line._match_reference_open_items(partner=st_line.partner_id or None)
        if not candidates and st_line.partner_id:
            candidates = st_line._get_open_items_for_auto_match(partner=st_line.partner_id)
            candidates = candidates.filtered(
                lambda aml: abs(abs(aml.amount_residual) - target) <= tolerance
            )
        if not candidates:
            return False
        if not st_line.partner_id and len(candidates) != 1:
            return False
        reverse = self.matching_order != "old_first"
        candidates = candidates.sorted(lambda a: (a.date, a.id), reverse=reverse)
        selected = self.env["account.move.line"]
        covered = 0.0
        for aml in candidates:
            selected |= aml
            covered += abs(aml.amount_residual)
            if covered >= target - tolerance:
                break
        if not selected:
            return False
        st_line.set_line_bank_statement_line(selected.ids)
        if st_line.is_reconciled:
            st_line._recompute_liquidity_line_partner()
        return True
