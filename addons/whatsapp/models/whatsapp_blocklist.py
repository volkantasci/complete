# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError

from ..tools.whatsapp_api import WhatsAppApi, WhatsAppError
from ..tools.whatsapp_utils import format_wa_phone


class WhatsAppBlocklist(models.Model):
    _name = "whatsapp.blocklist"
    _description = "WhatsApp Blocklist"
    _inherit = ["mail.thread"]
    _rec_name = "number"
    _order = "wa_account_id, id desc"

    _unique_number_account = models.Constraint(
        "UNIQUE(number, wa_account_id)",
        "This phone number is already in the blocklist for this WhatsApp Account.",
    )

    number = fields.Char(string="WhatsApp Number", required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    wa_account_id = fields.Many2one(
        "whatsapp.account",
        string="WhatsApp Account",
        required=True,
        ondelete="cascade",
        tracking=True,
        default=lambda self: self.env["whatsapp.account"].search(
            [("allowed_company_ids", "in", self.env.companies.ids)], limit=1
        ),
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("number"):
                formatted = format_wa_phone(
                    vals["number"], force_format="E164", raise_exception=False
                )
                if formatted:
                    vals["number"] = formatted
        records = super().create(vals_list)
        if not self.env.context.get("wa_skip_block_sync"):
            records._action_update_block_status(block=True)
        return records

    def write(self, vals):
        if vals.get("number"):
            formatted = format_wa_phone(vals["number"], force_format="E164", raise_exception=False)
            if formatted:
                vals["number"] = formatted
        return super().write(vals)

    def _action_update_block_status(self, block=True):
        by_account = {}
        for rec in self:
            by_account.setdefault(rec.wa_account_id, []).append(rec.number)
        for account, numbers in by_account.items():
            if not account:
                continue
            api_client = WhatsAppApi(account)
            try:
                api_client.update_blocklist(numbers, block=block)
            except WhatsAppError as exc:
                raise UserError(exc.error_message) from exc
            # Notify open Discuss channels matching these numbers
            wa_nums = [
                format_wa_phone(n, force_format="WHATSAPP") or n.lstrip("+") for n in numbers
            ]
            channels = (
                self.env["discuss.channel"]
                .sudo()
                .search(
                    [
                        ("channel_type", "=", "whatsapp"),
                        ("wa_account_id", "=", account.id),
                        ("whatsapp_number", "in", wa_nums),
                    ]
                )
            )
            if channels:
                channels.invalidate_recordset(["whatsapp_channel_blocked"])
                for ch in channels:
                    Store(bus_channel=ch).add(
                        ch, lambda res, blocked=block: res.attr("whatsapp_channel_blocked", blocked)
                    )
        return True

    def button_block_number(self):
        self.write({"active": True})
        self._action_update_block_status(block=True)
        return True

    def button_unblock_number(self):
        self.write({"active": False})
        self._action_update_block_status(block=False)
        return True

    def action_archive(self):
        res = super().action_archive()
        if not self.env.context.get("wa_skip_block_sync"):
            self._action_update_block_status(block=False)
        return res

    def action_unarchive(self):
        res = super().action_unarchive()
        if not self.env.context.get("wa_skip_block_sync"):
            self._action_update_block_status(block=True)
        return res
