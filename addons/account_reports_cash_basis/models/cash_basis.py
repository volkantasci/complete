# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import SQL


class AccountMoveCashBasis(models.Model):
    _inherit = "account.move"

    impacting_cash_basis = fields.Boolean(
        "Impacting Cash Basis", store=False, search="_search_impacting_cash_basis"
    )

    @api.model
    def _search_impacting_cash_basis(self, operator: str, value) -> list:
        self.env.flush_all()
        vals = set(value) if isinstance(value, (list, tuple, set)) else {bool(value)}
        if vals == {True, False}:
            return []
        want = (True in vals) if operator in ("=", "in") else (False in vals)
        cids = tuple(
            int(c) for c in (self.env.context.get("allowed_company_ids") or self.env.companies.ids)
        ) or (0,)
        self.env.cr.execute(
            """
            WITH ar_ap_moves AS (
                SELECT DISTINCT aml.move_id
                FROM account_move_line aml
                JOIN account_account aa ON aa.id = aml.account_id
                JOIN account_journal aj ON aj.id = aml.journal_id
                WHERE aml.company_id IN %s
                  AND aj.type NOT IN ('bank', 'cash')
                  AND aa.account_type IN ('asset_receivable', 'liability_payable')
            ),
            settled_moves AS (
                SELECT DISTINCT aml.move_id
                FROM account_move_line aml
                JOIN account_account aa ON aa.id = aml.account_id
                JOIN account_partial_reconcile apr
                  ON apr.debit_move_id = aml.id OR apr.credit_move_id = aml.id
                WHERE aml.company_id IN %s
                  AND aa.account_type IN ('asset_receivable', 'liability_payable')
                  AND apr.amount > 0
            )
            SELECT am.id
            FROM account_move am
            LEFT JOIN ar_ap_moves ar ON ar.move_id = am.id
            LEFT JOIN settled_moves sm ON sm.move_id = am.id
            WHERE am.company_id IN %s
              AND (ar.move_id IS NULL OR sm.move_id IS NOT NULL)
            """,
            (cids, cids, cids),
        )
        hit_ids = [row[0] for row in self.env.cr.fetchall()]
        return [("id", "in", hit_ids or [-1])] if want else [("id", "not in", hit_ids or [-1])]


class AccountMoveLineCashBasis(models.Model):
    _inherit = "account.move.line"

    def _search(self, domain, offset=0, limit=None, order=None, **kwargs):
        query = super()._search(domain, offset=offset, limit=limit, order=order, **kwargs)
        if (
            self.env.context.get("account_report_cash_basis")
            and "account_move_line" in query._joins
        ):
            kind, _tbl, cond = query._joins["account_move_line"]
            query._joins["account_move_line"] = (
                kind,
                SQL("pg_temp.cash_basis_temp_account_move_line"),
                cond,
            )
        return query


class AccountReportCashBasis(models.Model):
    _inherit = "account.report"

    filter_cash_basis = fields.Boolean("Cash Basis", default=False)

    def _init_options_filters(self, options: dict, prev: dict) -> None:
        super()._init_options_filters(options, prev)
        enabled = bool(self.filter_cash_basis or self.root_report_id.filter_cash_basis)
        options["filter_cash_basis"] = enabled
        options["cash_basis"] = bool(prev.get("cash_basis", False) and enabled)

    def _prepare_lines_for_cash_basis(self, options: dict) -> None:
        """Materialize transaction-local prorated journal items for cash-basis evaluation."""
        self.env.flush_all()
        cids = tuple(int(c) for c in (options.get("company_ids") or self.env.companies.ids)) or (0,)
        states = ("posted", "draft") if options.get("all_entries") else ("posted",)
        cr = self.env.cr
        cr.execute("DROP TABLE IF EXISTS pg_temp.cash_basis_temp_account_move_line")
        cr.execute(
            """
            CREATE TEMPORARY TABLE cash_basis_temp_account_move_line (
                LIKE account_move_line INCLUDING DEFAULTS
            ) ON COMMIT DROP
            """
        )
        cr.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'account_move_line'
              AND is_generated = 'NEVER'
            ORDER BY ordinal_position
            """
        )
        col_names = [row[0] for row in cr.fetchall()]
        col_list = ", ".join(f'"{c}"' for c in col_names)
        raw_select = ", ".join(f'aml."{c}"' for c in col_names)
        # 1. Pass through bank/cash entries and moves touching no receivable/payable account.
        cr.execute(
            f"""
            INSERT INTO pg_temp.cash_basis_temp_account_move_line ({col_list})
            SELECT {raw_select}
            FROM account_move_line aml
            JOIN account_journal aj ON aj.id = aml.journal_id
            WHERE aml.company_id IN %s
              AND aml.parent_state IN %s
              AND (
                  aj.type IN ('bank', 'cash')
                  OR NOT EXISTS (
                      SELECT 1
                      FROM account_move_line peer
                      JOIN account_account pa ON pa.id = peer.account_id
                      WHERE peer.move_id = aml.move_id
                        AND pa.account_type IN ('asset_receivable', 'liability_payable')
                  )
              )
            """,
            (cids, states),
        )
        # 2. Prorate accrual AR/AP moves by each matched partial reconciliation settlement ratio.
        overrides = {
            "date": "GREATEST(aml.date, counter.date)",
            "debit": "COALESCE(aml.debit, 0) * pr.ratio",
            "credit": "COALESCE(aml.credit, 0) * pr.ratio",
            "balance": "COALESCE(aml.balance, 0) * pr.ratio",
            "amount_currency": "COALESCE(aml.amount_currency, 0) * pr.ratio",
        }
        select_list = ", ".join(overrides.get(c, f'aml."{c}"') for c in col_names)
        cr.execute(
            f"""
            WITH ar_ap_totals AS (
                SELECT aml.move_id, SUM(ABS(aml.balance)) AS total_open
                FROM account_move_line aml
                JOIN account_account aa ON aa.id = aml.account_id
                JOIN account_journal aj ON aj.id = aml.journal_id
                WHERE aml.company_id IN %s
                  AND aml.parent_state IN %s
                  AND aj.type NOT IN ('bank', 'cash')
                  AND aa.account_type IN ('asset_receivable', 'liability_payable')
                GROUP BY aml.move_id
                HAVING SUM(ABS(aml.balance)) > 0
            ),
            partials AS (
                SELECT
                    base.move_id,
                    apr.credit_move_id AS counter_id,
                    (apr.amount::numeric / tot.total_open::numeric) AS ratio
                FROM account_move_line base
                JOIN account_account ba ON ba.id = base.account_id
                JOIN ar_ap_totals tot ON tot.move_id = base.move_id
                JOIN account_partial_reconcile apr ON apr.debit_move_id = base.id
                WHERE ba.account_type IN ('asset_receivable', 'liability_payable')
                  AND apr.amount > 0
                UNION ALL
                SELECT
                    base.move_id,
                    apr.debit_move_id AS counter_id,
                    (apr.amount::numeric / tot.total_open::numeric) AS ratio
                FROM account_move_line base
                JOIN account_account ba ON ba.id = base.account_id
                JOIN ar_ap_totals tot ON tot.move_id = base.move_id
                JOIN account_partial_reconcile apr ON apr.credit_move_id = base.id
                WHERE ba.account_type IN ('asset_receivable', 'liability_payable')
                  AND apr.amount > 0
            )
            INSERT INTO pg_temp.cash_basis_temp_account_move_line ({col_list})
            SELECT {select_list}
            FROM account_move_line aml
            JOIN partials pr ON pr.move_id = aml.move_id
            JOIN account_move_line counter ON counter.id = pr.counter_id
            WHERE aml.company_id IN %s
              AND aml.parent_state IN %s
              AND counter.parent_state IN %s
            """,
            (cids, states, cids, states, states),
        )
        cr.execute("CREATE INDEX ON pg_temp.cash_basis_temp_account_move_line (account_id, date)")
        cr.execute("CREATE INDEX ON pg_temp.cash_basis_temp_account_move_line (company_id, date)")

    def _prepare_analytic_lines_for_cash_basis(self, options: dict) -> None:
        """Materialize transaction-local prorated analytic lines mirroring cash-basis ratios."""
        cids = tuple(int(c) for c in (options.get("company_ids") or self.env.companies.ids)) or (0,)
        states = ("posted", "draft") if options.get("all_entries") else ("posted",)
        cr = self.env.cr
        cr.execute("DROP TABLE IF EXISTS pg_temp.analytic_cash_basis_temp_account_move_line")
        cr.execute(
            """
            CREATE TEMPORARY TABLE analytic_cash_basis_temp_account_move_line (
                LIKE account_analytic_line INCLUDING DEFAULTS
            ) ON COMMIT DROP
            """
        )
        cr.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'account_analytic_line'
              AND is_generated = 'NEVER'
            ORDER BY ordinal_position
            """
        )
        col_names = [row[0] for row in cr.fetchall()]
        col_list = ", ".join(f'"{c}"' for c in col_names)
        overrides = {
            "date": "cb.date",
            "amount": (
                "CASE WHEN ABS(COALESCE(orig.balance, 0)) > 0 "
                "THEN al.amount * (cb.balance / orig.balance) ELSE al.amount END"
            ),
        }
        select_list = ", ".join(overrides.get(c, f'al."{c}"') for c in col_names)
        cr.execute(
            f"""
            INSERT INTO pg_temp.analytic_cash_basis_temp_account_move_line ({col_list})
            SELECT {select_list}
            FROM account_analytic_line al
            JOIN account_move_line orig ON orig.id = al.move_line_id
            JOIN pg_temp.cash_basis_temp_account_move_line cb ON cb.id = al.move_line_id
            WHERE orig.company_id IN %s
              AND orig.parent_state IN %s
            """,
            (cids, states),
        )

    def _prepare_query_context(self, options: dict) -> dict:
        ctx = super()._prepare_query_context(options)
        if options.get("cash_basis"):
            self._prepare_lines_for_cash_basis(options)
            self._prepare_analytic_lines_for_cash_basis(options)
            ctx["account_report_cash_basis"] = True
        return ctx

    def _get_cash_basis_audit_domain(self, options: dict) -> list:
        if options.get("cash_basis"):
            return [("move_id.impacting_cash_basis", "=", True)]
        return super()._get_cash_basis_audit_domain(options)

    def _query_move_line_dicts(self, domain: list, options: dict, ctx: dict) -> list[dict]:
        if not ctx.get("account_report_cash_basis"):
            return super()._query_move_line_dicts(domain, options, ctx)
        aml_env = self.env["account.move.line"].with_context(ctx)
        query = aml_env._search(domain, order="date asc, id asc")
        t = query.table
        sql = query.select(
            t.id,
            t.move_id,
            t.name,
            t.date,
            t.date_maturity,
            t.account_id,
            t.partner_id,
            t.journal_id,
            t.currency_id,
            t.company_id,
            t.debit,
            t.credit,
            t.balance,
            t.amount_currency,
            t.analytic_distribution,
            t.matching_number,
            t.reconciled,
            t.tax_line_id,
            t.deferred_start_date,
            t.deferred_end_date,
        )
        raw_rows = aml_env.env.execute_query(sql)
        if not raw_rows:
            return []
        moves = {
            m.id: m
            for m in self.env["account.move"].sudo().browse({r[1] for r in raw_rows if r[1]})
        }
        accs = {
            a.id: a
            for a in self.env["account.account"].sudo().browse({r[5] for r in raw_rows if r[5]})
        }
        partners = {
            p.id: p for p in self.env["res.partner"].sudo().browse({r[6] for r in raw_rows if r[6]})
        }
        journals = {
            j.id: j
            for j in self.env["account.journal"].sudo().browse({r[7] for r in raw_rows if r[7]})
        }
        result = []
        for r in raw_rows:
            mv = moves.get(r[1])
            acc = accs.get(r[5])
            pt = partners.get(r[6])
            jrn = journals.get(r[7])
            result.append(
                {
                    "id": r[0],
                    "move_id": r[1],
                    "move_name": mv.name if mv else "",
                    "name": r[2] or (mv.name if mv else ""),
                    "date": r[3],
                    "date_maturity": r[4],
                    "invoice_date": (mv.invoice_date or r[3]) if mv else r[3],
                    "account_id": r[5],
                    "account_code": acc.code if acc else "",
                    "account_name": acc.name if acc else "",
                    "account_type": acc.account_type if acc else "",
                    "partner_id": r[6] or False,
                    "partner_name": pt.display_name if pt else "",
                    "journal_id": r[7],
                    "journal_code": jrn.code if jrn else "",
                    "journal_name": jrn.name if jrn else "",
                    "currency_id": r[8],
                    "company_id": r[9],
                    "debit": float(r[10] or 0.0),
                    "credit": float(r[11] or 0.0),
                    "balance": float(r[12] or 0.0),
                    "amount_currency": float(r[13] or 0.0),
                    "analytic_distribution": r[14] or {},
                    "matching_number": r[15] or "",
                    "reconciled": bool(r[16]),
                    "tax_line_id": r[17] or False,
                    "deferred_start_date": r[18],
                    "deferred_end_date": r[19],
                }
            )
        return result
