# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models

_DOC_MODEL = "documents.document"
_BOARD_MODEL = "spreadsheet.dashboard"


class DocumentDashboardCapability(models.Model):
    _inherit = _DOC_MODEL

    def _get_spreadsheet_metadata(self, access_token: str | None = None) -> dict:
        meta = super()._get_spreadsheet_metadata(access_token=access_token)
        meta["can_add_to_dashboard"] = bool(
            self._is_internal_user() and self.env[_BOARD_MODEL].has_access("create")
        )
        return meta
