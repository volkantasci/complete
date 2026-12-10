# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import _, models
from odoo.exceptions import UserError

_REQ_MODEL = "sign.request"
_DOC_MODEL = "documents.document"
_OSHEET_MIME = "application/o-spreadsheet"


class SignRequestSpreadsheetExport(models.Model):
    _inherit = _REQ_MODEL

    def action_open_selected_requests_spreadsheet(self) -> dict:
        if not self:
            raise UserError(_("Choose at least one completed signature request to export."))
        templates = self.mapped("template_id")
        if len(templates) != 1:
            raise UserError(
                _(
                    "Answers can only be exported for one signature template at a time. "
                    "Group the list by template before selecting requests."
                )
            )
        completed = self.filtered(lambda req: req.state == "signed")
        if not completed:
            raise UserError(_("None of the selected signature requests have been signed yet."))
        template = templates[0]
        workbook = template._build_spreadsheet_data(sign_requests=completed)
        dest_folder = template._get_sign_answers_folder_sudo()
        created = self.env[_DOC_MODEL].create(
            {
                "name": _("%s - Answers", template.name),
                "type": "binary",
                "handler": "spreadsheet",
                "mimetype": _OSHEET_MIME,
                "folder_id": dest_folder.id,
                "owner_id": self.env.uid if not self.env.user.share else False,
                "spreadsheet_data": json.dumps(workbook),
            }
        )
        return created.action_open_spreadsheet()
