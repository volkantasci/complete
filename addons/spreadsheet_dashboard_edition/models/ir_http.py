# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        info = super().session_info()
        if not info.get("can_insert_in_spreadsheet"):
            user = self.env.user
            if user and not user._is_public():
                info["can_insert_in_spreadsheet"] = user.has_group(
                    "spreadsheet_dashboard.group_dashboard_manager"
                )
        return info
