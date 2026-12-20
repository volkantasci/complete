# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models
from odoo.tools import SQL


class EquityCapTable(models.Model,):
    _name = "equity.cap.table"
    _description = "Equity Cap Table"
    _auto = False
    _order = "partner_id, holder_id, security_class_id"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="partner_id.company_id",
        readonly=True,
    )
    partner_id = fields.Many2one("res.partner", string="Company", readonly=True)
    holder_id = fields.Many2one("res.partner", string="Shareholder", readonly=True)
    security_class_id = fields.Many2one(
        "equity.security.class", string="Security Class", readonly=True
    )
    securities = fields.Float(string="Securities", readonly=True)
    securities_type = fields.Selection(
        related="security_class_id.class_type", string="Type", readonly=True
    )
    votes = fields.Float(string="Votes", readonly=True)
    ownership = fields.Float(string="Ownership %", readonly=True)
    voting_rights = fields.Float(string="Voting Rights %", readonly=True)
    dividend_payout = fields.Float(string="Dividend Payout %", readonly=True)
    dilution = fields.Float(string="Fully Diluted %", readonly=True)
    valuation = fields.Float(string="Valuation", readonly=True)

    @property
    def _table_sql(self):
        self.env["equity.transaction"].flush_model()
        self.env["equity.security.class"].flush_model()
        self.env["equity.valuation"].flush_model()
        current_date = self.env.context.get("current_date") or fields.Date.context_today(self)
        excluded_id = self.env.context.get("current_transaction_id") or 0
        query = SQL(
            """
            WITH legs AS (
                SELECT t.id AS transaction_id,
                       t.partner_id AS partner_id,
                       t.subscriber_id AS holder_id,
                       t.security_class_id AS security_class_id,
                       t.securities::double precision AS securities
                  FROM equity_transaction t
                 WHERE t.transaction_type = 'issuance'
                   AND t.date <= %(current_date)s
                   AND t.id <> %(excluded_id)s
                UNION ALL
                SELECT t.id,
                       t.partner_id,
                       t.subscriber_id,
                       t.security_class_id,
                       t.securities::double precision
                  FROM equity_transaction t
                 WHERE t.transaction_type = 'transfer'
                   AND t.subscriber_id IS NOT NULL
                   AND t.date <= %(current_date)s
                   AND t.id <> %(excluded_id)s
                UNION ALL
                SELECT t.id,
                       t.partner_id,
                       t.seller_id,
                       t.security_class_id,
                       -t.securities::double precision
                  FROM equity_transaction t
                 WHERE t.transaction_type = 'transfer'
                   AND t.seller_id IS NOT NULL
                   AND t.date <= %(current_date)s
                   AND t.id <> %(excluded_id)s
                UNION ALL
                SELECT t.id,
                       t.partner_id,
                       t.subscriber_id,
                       t.security_class_id,
                       -t.securities::double precision
                  FROM equity_transaction t
                 WHERE t.transaction_type = 'cancellation'
                   AND t.subscriber_id IS NOT NULL
                   AND t.date <= %(current_date)s
                   AND t.id <> %(excluded_id)s
                UNION ALL
                SELECT t.id,
                       t.partner_id,
                       t.subscriber_id,
                       t.security_class_id,
                       -t.securities::double precision
                  FROM equity_transaction t
                 WHERE t.transaction_type = 'exercise'
                   AND t.subscriber_id IS NOT NULL
                   AND t.date <= %(current_date)s
                   AND t.id <> %(excluded_id)s
                UNION ALL
                SELECT t.id,
                       t.partner_id,
                       t.subscriber_id,
                       t.destination_class_id,
                       t.securities::double precision
                  FROM equity_transaction t
                 WHERE t.transaction_type = 'exercise'
                   AND t.subscriber_id IS NOT NULL
                   AND t.destination_class_id IS NOT NULL
                   AND t.date <= %(current_date)s
                   AND t.id <> %(excluded_id)s
            ),
            aggregated AS (
                SELECT partner_id,
                       holder_id,
                       security_class_id,
                       SUM(securities) AS securities
                  FROM legs
              GROUP BY partner_id, holder_id, security_class_id
                HAVING SUM(securities) <> 0
            ),
            classed AS (
                SELECT aggregated.*,
                       sc.class_type,
                       sc.share_votes,
                       sc.dividend_payout
                  FROM aggregated
                  JOIN equity_security_class sc
                    ON sc.id = aggregated.security_class_id
            ),
            company_totals AS (
                SELECT partner_id,
                       SUM(CASE WHEN class_type = 'shares' THEN securities ELSE 0 END)
                           AS total_shares,
                       SUM(securities * share_votes) AS total_votes,
                       SUM(CASE WHEN dividend_payout THEN securities ELSE 0 END)
                           AS total_dividends,
                       SUM(securities) AS total_securities
                  FROM classed
              GROUP BY partner_id
            ),
            valued AS (
                SELECT classed.*,
                       CASE
                           WHEN company_totals.total_shares <> 0
                            AND classed.class_type = 'shares'
                           THEN classed.securities / company_totals.total_shares
                           ELSE 0
                       END AS ownership_ratio,
                       CASE
                           WHEN company_totals.total_votes <> 0
                           THEN (classed.securities * classed.share_votes)
                                / company_totals.total_votes
                           ELSE 0
                       END AS voting_ratio,
                       CASE
                           WHEN company_totals.total_dividends <> 0
                            AND classed.dividend_payout
                           THEN classed.securities / company_totals.total_dividends
                           ELSE 0
                       END AS dividend_ratio,
                       CASE
                           WHEN company_totals.total_securities <> 0
                           THEN classed.securities / company_totals.total_securities
                           ELSE 0
                       END AS dilution_ratio,
                       COALESCE(latest.valuation::double precision, 0) AS latest_valuation
                  FROM classed
                  JOIN company_totals
                    ON company_totals.partner_id = classed.partner_id
                  LEFT JOIN LATERAL (
                      SELECT valuation.valuation
                        FROM equity_valuation valuation
                       WHERE valuation.partner_id = classed.partner_id
                         AND valuation.date <= %(current_date)s
                    ORDER BY valuation.date DESC, valuation.id DESC
                       LIMIT 1
                  ) latest ON TRUE
            )
            SELECT (ROW_NUMBER() OVER (
                        ORDER BY partner_id, holder_id NULLS LAST, security_class_id
                    ))::integer AS id,
                   partner_id,
                   holder_id,
                   security_class_id,
                   securities,
                   securities * share_votes AS votes,
                   ownership_ratio * 100 AS ownership,
                   voting_ratio * 100 AS voting_rights,
                   dividend_ratio * 100 AS dividend_payout,
                   dilution_ratio * 100 AS dilution,
                   dilution_ratio * latest_valuation AS valuation
              FROM valued
            """,
            current_date=current_date,
            excluded_id=excluded_id,
        )
        return SQL("(%s)", query)

    def search(self, domain, offset=0, limit=None, order=None):
        records = super().search(domain, offset=offset, limit=limit, order=order)
        if records:
            records.fetch()
        return records

    @api.model
    def get_cap_table_data(self, partner_ids=None):
        self.env.flush_all()
        self.env["equity.cap.table"].invalidate_model()
        PartnerModel = self.env["res.partner"]
        if partner_ids is None:
            partner_ids = []
        elif isinstance(partner_ids, int):
            partner_ids = [partner_ids]
        elif isinstance(partner_ids, models.BaseModel):
            partner_ids = partner_ids.ids
        else:
            partner_ids = list(partner_ids)

        if not partner_ids:
            rows = self.search([])
            partner_ids = list(dict.fromkeys(rows.mapped("partner_id").ids))
            if not partner_ids:
                transactions = self.env["equity.transaction"].search([])
                partner_ids = list(dict.fromkeys(transactions.mapped("partner_id").ids))

        current_date = self.env.context.get("current_date") or fields.Date.context_today(self)
        result = {}
        for company in PartnerModel.browse(partner_ids).exists():
            rows = self.search([("partner_id", "=", company.id)])
            classes = sorted(
                rows.mapped("security_class_id"),
                key=lambda security_class: (
                    security_class.sequence,
                    security_class.name or "",
                    security_class.id,
                ),
            )
            class_payload = [
                {
                    "id": security_class.id,
                    "name": security_class.name,
                    "class_type": security_class.class_type,
                    "sequence": security_class.sequence,
                }
                for security_class in classes
            ]
            holders = {}
            totals_by_class = {str(security_class.id): 0.0 for security_class in classes}
            for row in rows:
                holder_id = row.holder_id.id or False
                holder = holders.get(holder_id)
                if holder is None:
                    holder = {
                        "holder_id": holder_id,
                        "name": row.holder_id.name or self.env._("Unassigned"),
                        "securities_by_class": {
                            str(security_class.id): 0.0 for security_class in classes
                        },
                        "securities": 0.0,
                        "ownership": 0.0,
                        "voting_rights": 0.0,
                        "dividend_payout": 0.0,
                        "dilution": 0.0,
                        "valuation": 0.0,
                    }
                    holders[holder_id] = holder
                class_key = str(row.security_class_id.id)
                holder["securities_by_class"][class_key] = (
                    holder["securities_by_class"].get(class_key, 0.0) + row.securities
                )
                holder["securities"] += row.securities
                holder["ownership"] += row.ownership
                holder["voting_rights"] += row.voting_rights
                holder["dividend_payout"] += row.dividend_payout
                holder["dilution"] += row.dilution
                holder["valuation"] += row.valuation
                totals_by_class[class_key] = totals_by_class.get(class_key, 0.0) + row.securities

            holder_list = sorted(
                holders.values(),
                key=lambda holder: (
                    holder["holder_id"] is False,
                    holder["holder_id"] or 0,
                ),
            )
            totals = {
                "securities_by_class": totals_by_class,
                "securities": sum(totals_by_class.values()),
                "ownership": sum(holder["ownership"] for holder in holder_list),
                "voting_rights": sum(holder["voting_rights"] for holder in holder_list),
                "dividend_payout": sum(holder["dividend_payout"] for holder in holder_list),
                "dilution": sum(holder["dilution"] for holder in holder_list),
                "valuation": sum(holder["valuation"] for holder in holder_list),
            }
            valuation = self.env["equity.valuation"].search(
                [("partner_id", "=", company.id), ("date", "<=", current_date)],
                order="date DESC, id DESC",
                limit=1,
            )
            latest_valuation = valuation.valuation if valuation else 0.0
            currency = (
                company.equity_currency_id
                or company.company_id.currency_id
                or self.env.company.currency_id
            )
            result[company.id] = {
                "partner_id": company.id,
                "name": company.name,
                "currency": {
                    "id": currency.id,
                    "symbol": currency.symbol,
                    "position": currency.position,
                    "decimal_places": currency.decimal_places,
                },
                "classes": class_payload,
                "holders": holder_list,
                "totals": totals,
                "latest_valuation": latest_valuation,
                "has_data": bool(holder_list),
            }
        return result
