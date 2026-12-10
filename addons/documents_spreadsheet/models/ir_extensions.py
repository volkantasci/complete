# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HttpSessionSpreadsheetFlag(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self) -> dict:
        info = super().session_info()
        user = self.env.user
        has_doc_access = bool(
            user and not user._is_public() and user.has_group("documents.group_documents_user")
        )
        info["can_insert_in_spreadsheet"] = bool(
            info.get("can_insert_in_spreadsheet") or has_doc_access
        )
        return info


class MenuBlacklistSpreadsheetTemplates(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self) -> list[int]:
        hidden = list(super()._load_menus_blacklist())
        if self.env.user.has_group("documents.group_documents_manager"):
            personal_menu = self.env.ref(
                "documents_spreadsheet.menu_technical_my_spreadsheet_template",
                raise_if_not_found=False,
            )
            if personal_menu and personal_menu.id not in hidden:
                hidden.append(personal_menu.id)
        return hidden
