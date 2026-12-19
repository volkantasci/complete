# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import SQL

_EMPTY_SQL = SQL()


class HrRecruitmentReport(
    models.Model,
):
    _inherit = "hr.recruitment" + ".report"

    has_referrer = fields.Integer(
        string="Has Referrer", readonly=True, aggregator="sum"
    )
    referral_hired = fields.Integer(
        string="Referral Hired", readonly=True, aggregator="sum"
    )

    def _query(self, fields=_EMPTY_SQL, from_clause=_EMPTY_SQL):
        extra = SQL(
            """
            CASE WHEN a.ref_user_id IS NOT NULL THEN 1 ELSE 0 END AS has_referrer,
            CASE
                WHEN a.ref_user_id IS NOT NULL
                 AND a.refuse_reason_id IS NULL
                 AND a.active IS TRUE
                 AND a.date_closed IS NOT NULL
                THEN 1 ELSE 0
            END AS referral_hired
            """
        )
        if fields:
            fields = SQL("%s, %s", fields, extra)
        else:
            fields = extra
        return super()._query(fields=fields, from_clause=from_clause)

    def init(self):
        super().init()
