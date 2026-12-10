# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import SQL


class LivechatChannelTicketReport(models.Model):
    _inherit = "im_livechat.report.channel"

    tickets_created = fields.Integer(
        string="Tickets created",
        readonly=True,
        aggregator="sum",
    )

    def _select(self) -> SQL:
        return SQL(
            "%s, COALESCE(helpdesk_ticket_stats.ticket_count, 0) AS tickets_created",
            super()._select(),
        )

    def _from(self) -> SQL:
        return SQL(
            """
            %s
            LEFT JOIN LATERAL (
                SELECT COUNT(ht.id)::int AS ticket_count
                  FROM helpdesk_ticket ht
                 WHERE ht.origin_channel_id = C.id
            ) AS helpdesk_ticket_stats ON TRUE
            """,
            super()._from(),
        )
