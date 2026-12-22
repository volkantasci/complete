# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import models


class LoyaltyCard(models.Model):
    _inherit = "loyalty.card"

    def _get_helpdesk_html_link(self):
        self.ensure_one()
        href = f"/odoo/action-helpdesk_sale_loyalty.loyalty_open_card_action/{self.id}"
        return Markup('<a href="%s" data-oe-model="loyalty.card" data-oe-id="%s">%s</a>') % (
            href,
            self.id,
            self.display_name,
        )
