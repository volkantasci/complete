# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class MeetingRoomIrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _get_translation_frontend_modules_name(cls) -> list[str]:
        modules = list(super()._get_translation_frontend_modules_name())
        if "room" not in modules:
            modules.append("room")
        return modules
