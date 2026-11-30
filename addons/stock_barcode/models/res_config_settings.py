# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettingsBarcode(models.TransientModel):
    _inherit = "res.config.settings"

    barcode_nomenclature_id = fields.Many2one(
        related="company_id.nomenclature_id",
        string="Barcode Nomenclature",
        readonly=False,
    )
    show_barcode_nomenclature = fields.Boolean(
        compute="_compute_cb_barcode_settings_flags",
    )
    stock_barcode_demo_active = fields.Boolean(
        compute="_compute_cb_barcode_settings_flags",
    )
    stock_barcode_mute_sound_notifications = fields.Boolean(
        string="Mute Barcode application sounds",
        config_parameter="stock_barcode.mute_sound_notifications",
        help="Silence success, notice, and error chimes inside the Barcode interface.",
    )
    barcode_separator_regex = fields.Char(
        string="Multiscan Separator",
        config_parameter="stock_barcode.barcode_separator_regex",
        default="[;,]",
        help="Pattern splitting a composite scan payload into sequential barcodes.",
    )
    barcode_max_time_between_keys_in_ms = fields.Integer(
        string="Max time between each key",
        config_parameter="barcode.max_time_between_keys_in_ms",
        default=150,
        help="Upper limit in milliseconds between consecutive scanner keystrokes.",
    )
    barcode_rfid_batch_time = fields.Integer(
        string="RFID Timer",
        config_parameter="stock_barcode.barcode_rfid_batch_time",
        default=1000,
        help="Collection window in milliseconds for grouping rapid mobile reader reads.",
    )

    @api.depends("module_stock_barcode")
    def _compute_cb_barcode_settings_flags(self):
        nomenclature_count = self.env["barcode.nomenclature"].search_count([])
        demo_mod = self.env["ir.module.module"].sudo().search(
            [("name", "=", "stock"), ("demo", "=", True)], limit=1
        )
        demo_active = bool(demo_mod)
        for rec in self:
            rec.show_barcode_nomenclature = bool(
                rec.module_stock_barcode and nomenclature_count > 1
            )
            rec.stock_barcode_demo_active = demo_active

    @api.constrains("barcode_max_time_between_keys_in_ms", "barcode_rfid_batch_time")
    def _check_cb_positive_timings(self):
        for rec in self:
            if rec.barcode_max_time_between_keys_in_ms <= 0:
                raise ValidationError(_("Max time between each key must be positive."))
            if rec.barcode_rfid_batch_time <= 0:
                raise ValidationError(_("RFID Timer must be positive."))

    def action_print_barcode_commands_and_operation_types(self):
        url = (
            "/stock_barcode/print_inventory_commands"
            "?barcode_type=barcode_commands_and_operation_types"
        )
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "new",
        }

    def action_print_storage_locations(self):
        return {
            "type": "ir.actions.act_url",
            "url": "/stock_barcode/print_inventory_commands?barcode_type=locations",
            "target": "new",
        }

    def action_print_barcode_demo_sheet(self):
        return {
            "type": "ir.actions.act_url",
            "url": "/stock_barcode/print_inventory_commands?barcode_type=demo_sheet",
            "target": "new",
        }
