# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompleteBarcodeScanLog(models.Model):
    _name = "complete.barcode.scan.log"
    _description = "Warehouse Barcode Scan Audit Log"
    _order = "scan_date desc, id desc"

    scan_date = fields.Datetime(
        string="Scanned On",
        default=fields.Datetime.now,
        required=True,
        readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Operator",
        default=lambda self: self.env.user,
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
        readonly=True,
    )
    barcode = fields.Char(string="Barcode", required=True, readonly=True)
    matched_kind = fields.Selection(
        selection=[
            ("product", "Product"),
            ("lot", "Lot / Serial"),
            ("location", "Location"),
            ("package", "Package"),
            ("command", "Command"),
            ("inventory", "Inventory Count"),
            ("unknown", "Unrecognized"),
        ],
        string="Entity Type",
        default="unknown",
        required=True,
        readonly=True,
    )
    picking_id = fields.Many2one(
        comodel_name="stock.picking",
        string="Transfer",
        ondelete="set null",
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        ondelete="set null",
        readonly=True,
    )
    location_id = fields.Many2one(
        comodel_name="stock.location",
        string="Location",
        ondelete="set null",
        readonly=True,
    )
    quantity_delta = fields.Float(string="Quantity Delta", default=0.0, readonly=True)
    message = fields.Char(string="Result", readonly=True)
