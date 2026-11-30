# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        info = super().session_info()
        user = self.env.user
        if user and user.has_group("base.group_user"):
            token = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_str("web_enterprise.token_map_box")
            )
            info["map_box_token"] = token or ""
        return info
