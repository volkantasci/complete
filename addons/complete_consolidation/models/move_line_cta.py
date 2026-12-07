# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import SQL


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    cta_value = fields.Monetary(
        string="CTA",
        currency_field="consolidation_currency_id",
        compute="_compute_cta_value",
        compute_sql="_compute_sql_cta_value",
        compute_sudo=True,
    )

    def _safe_consolidation_context(self, mode):
        ctx = dict(self.env.context)
        ctx["currency_translation"] = mode
        if not ctx.get("date_to"):
            ctx["date_to"] = str(fields.Date.context_today(self))
        return ctx

    def _compute_sql_cta_value(self, table):
        if len(self.env.companies.currency_id) <= 1:
            return SQL("0")
        active_mode = self.env.context.get("currency_translation", "current")
        if active_mode == "current":
            return SQL("0")
        cta_rate = self.with_context(
            self._safe_consolidation_context(active_mode)
        )._compute_sql_consolidation_rate(table)
        cur_rate = self.with_context(
            self._safe_consolidation_context("current")
        )._compute_sql_consolidation_rate(table)
        return SQL("((%s - %s) * %s)", cta_rate, cur_rate, table.balance)

    @api.depends_context("allowed_company_ids", "currency_translation", "date_from", "date_to")
    def _compute_cta_value(self):
        active_mode = self.env.context.get("currency_translation", "current")
        if len(self.env.companies.currency_id) <= 1 or active_mode == "current" or not self.ids:
            for line in self:
                line.cta_value = 0.0
            return
        safe_self = self.with_context(self._safe_consolidation_context(active_mode)).sudo()
        query = safe_self._search([("id", "in", self.ids)])
        rows = safe_self.env.execute_query(query.select(query.table.id, query.table.cta_value))
        by_id = {row_id: (val or 0.0) for row_id, val in rows}
        for line in self:
            line.cta_value = by_id.get(line._origin.id, 0.0)
