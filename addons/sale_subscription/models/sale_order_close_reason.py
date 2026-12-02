# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrderCloseReason(models.Model):
    _name = "sale.order.close.reason"
    _description = "Subscription Close Reason"
    _order = "sequence, id"

    name = fields.Char(string="Reason", required=True, translate=True)
    sequence = fields.Integer(default=10)
    visible_in_portal = fields.Boolean(string="Visible in Portal", default=True)
    retention_message = fields.Html(
        string="Retention Message",
        translate=True,
        help="Optional message displayed to customers before confirming portal cancellation.",
    )
    retention_button_text = fields.Char(
        string="Retention Button Label",
        translate=True,
    )
    retention_button_link = fields.Char(
        string="Retention Action URL",
    )
    is_protected = fields.Boolean(
        string="System Protected",
        default=False,
    )

    @api.ondelete(at_uninstall=False)
    def _prevent_protected_unlink(self):
        if any(reason.is_protected for reason in self):
            raise UserError(
                _(
                    "System close reasons cannot be deleted while automated "
                    "contract rules rely on them."
                )
            )
