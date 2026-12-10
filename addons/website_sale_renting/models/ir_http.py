# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrHttpRentalSession(models.AbstractModel):
    _inherit = "ir.http"

    def get_frontend_session_info(self):
        info = super().get_frontend_session_info()
        website = self.env.website
        info["website_tz"] = website.tz if website else "UTC"
        return info
