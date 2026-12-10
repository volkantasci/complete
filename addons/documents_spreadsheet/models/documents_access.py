# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo.exceptions import ValidationError

_ACCESS_MODEL = "documents.access"


class DocumentAccessSpreadsheetGuard(models.Model):
    _inherit = _ACCESS_MODEL

    @api.constrains("document_id", "partner_id", "group_id", "role")
    def _check_spreadsheet(self) -> None:
        for grant in self:
            doc = grant.document_id
            if doc and doc.handler == "frozen_spreadsheet" and grant.role == "edit":
                target = (
                    grant.partner_id.display_name
                    or grant.group_id.display_name
                    or _("the selected recipient")
                )
                raise ValidationError(
                    _(
                        "Cannot grant editor access on frozen spreadsheet '%(doc)s' to %(target)s.",
                        doc=doc.name,
                        target=target,
                    )
                )
