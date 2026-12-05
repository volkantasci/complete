# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class DigestDigest(models.Model):
    _inherit = "digest.digest"

    kpi_nbr_of_clicks = fields.Boolean("Social Media Clicks")
    kpi_nbr_of_clicks_value = fields.Integer(
        "Social Media Clicks Value",
        compute="_compute_kpi_nbr_of_clicks_value",
    )

    def _compute_kpi_nbr_of_clicks_value(self):
        self._raise_if_not_member_of("social.group_social_manager")
        start, end, companies = self._get_kpi_compute_parameters()
        company_ids = companies.ids
        counts_by_company = {}
        if company_ids:
            params = [tuple(company_ids)]
            date_clauses = []
            if start:
                date_clauses.append("ltc.create_date >= %s")
                params.append(start)
            if end:
                date_clauses.append("ltc.create_date < %s")
                params.append(end)
            date_sql = f" AND {' AND '.join(date_clauses)}" if date_clauses else ""
            self.env.cr.execute(
                f"""
                SELECT sp.company_id, COUNT(ltc.id)
                  FROM link_tracker_click ltc
                  JOIN link_tracker lt ON lt.id = ltc.link_id
                  JOIN social_post sp ON lt.utm_reference = ('social.post,' || sp.id::text)
                 WHERE sp.company_id IN %s{date_sql}
                 GROUP BY sp.company_id
                """,
                tuple(params),
            )
            counts_by_company = dict(self.env.cr.fetchall())

        for digest in self:
            company = digest.company_id or self.env.company
            digest.kpi_nbr_of_clicks_value = counts_by_company.get(company.id, 0)

    def _get_kpi_custom_settings(self, company, user):
        res = super()._get_kpi_custom_settings(company, user)
        res["kpi_action"]["kpi_nbr_of_clicks"] = "social.action_social_post_pivot"
        res["kpi_sequence"]["kpi_nbr_of_clicks"] = 14500
        return res
