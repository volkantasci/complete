# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class StockMoveLineBarcode(models.Model):
    _inherit = "stock.move.line"

    qty_done = fields.Float(
        string="Done",
        compute="_compute_cb_qty_done",
        inverse="_inverse_cb_qty_done",
        digits="Product Unit",
    )
    product_barcode = fields.Char(related="product_id.barcode", readonly=True)
    formatted_product_barcode = fields.Char(
        string="Formatted Barcode",
        compute="_compute_cb_formatted_barcode",
    )
    product_category_name = fields.Char(
        related="product_id.categ_id.complete_name",
        readonly=True,
    )
    product_reference_code = fields.Char(
        related="product_id.default_code",
        readonly=True,
    )
    image_1920 = fields.Image(related="product_id.image_1920", readonly=True)
    location_processed = fields.Boolean(
        string="Destination Scanned",
        default=False,
        copy=False,
    )
    dummy_id = fields.Char(string="Client Reference", store=False)
    parent_location_id = fields.Many2one(
        "stock.location",
        compute="_compute_cb_parent_locations",
    )
    parent_location_dest_id = fields.Many2one(
        "stock.location",
        compute="_compute_cb_parent_locations",
    )
    product_stock_quant_ids = fields.One2many(
        "stock.quant",
        compute="_compute_cb_product_stock_quants",
        string="Quantity in Stock",
    )
    hide_lot_name = fields.Boolean(compute="_compute_cb_lot_input_mode")
    hide_lot = fields.Boolean(compute="_compute_cb_lot_input_mode")
    lot_properties = fields.Properties(
        related="lot_id.lot_properties",
        definition="product_id.lot_properties_definition",
        readonly=True,
    )
    packaging_uom_id = fields.Many2one(
        related="move_id.packaging_uom_id",
        readonly=True,
    )
    packaging_uom_qty = fields.Float(
        related="move_id.packaging_uom_qty",
        readonly=True,
    )
    outermost_result_package_id = fields.Many2one(
        "stock.package",
        string="Destination Container Package",
        compute="_compute_cb_outermost_result_package",
        inverse="_inverse_cb_outermost_result_package",
    )

    def _get_fields_stock_barcode(self):
        return [
            "product_id",
            "location_id",
            "location_dest_id",
            "lot_id",
            "lot_name",
            "package_id",
            "result_package_id",
            "owner_id",
            "quantity",
            "picked",
            "uom_id",
            "move_id",
            "picking_id",
        ]

    @api.depends("quantity", "picked")
    def _compute_cb_qty_done(self):
        for line in self:
            line.qty_done = line.quantity if line.picked else 0.0

    def _inverse_cb_qty_done(self):
        for line in self:
            line.quantity = line.qty_done
            line.picked = bool(line.qty_done > 0.0)

    @api.depends("product_barcode")
    def _compute_cb_formatted_barcode(self):
        for line in self:
            if line.product_barcode:
                line.formatted_product_barcode = f"[{line.product_barcode}]"
            else:
                line.formatted_product_barcode = _("No Barcode")

    @api.depends("picking_id.location_id", "picking_id.location_dest_id")
    def _compute_cb_parent_locations(self):
        for line in self:
            line.parent_location_id = line.picking_id.location_id or line.location_id
            line.parent_location_dest_id = line.picking_id.location_dest_id or line.location_dest_id

    @api.depends("product_id", "picking_id.location_id")
    def _compute_cb_product_stock_quants(self):
        quant_model = self.env["stock.quant"]
        companies = self.env.companies.ids
        for line in self:
            if not line.product_id:
                line.product_stock_quant_ids = quant_model.browse()
                continue
            domain = [
                ("product_id", "=", line.product_id.id),
                ("quantity", ">", 0.0),
                ("location_id.usage", "=", "internal"),
                ("company_id", "in", companies),
            ]
            if line.picking_id.location_id and line.picking_id.location_id.usage == "internal":
                domain.append(("location_id", "child_of", line.picking_id.location_id.id))
            line.product_stock_quant_ids = quant_model.search(domain, limit=50)

    @api.depends(
        "tracking",
        "picking_id.picking_type_id.use_create_lots",
        "picking_id.picking_type_id.use_existing_lots",
    )
    def _compute_cb_lot_input_mode(self):
        for line in self:
            tracked = line.tracking in ("lot", "serial")
            ptype = line.picking_id.picking_type_id
            can_create = bool(ptype.use_create_lots) if ptype else False
            can_use_existing = bool(ptype.use_existing_lots) if ptype else True
            line.hide_lot_name = not (tracked and can_create)
            line.hide_lot = not (tracked and can_use_existing)

    @api.depends("result_package_id", "result_package_id.outermost_package_id")
    def _compute_cb_outermost_result_package(self):
        for line in self:
            pkg = line.result_package_id
            line.outermost_result_package_id = pkg.outermost_package_id if pkg else False

    def _inverse_cb_outermost_result_package(self):
        for line in self:
            container = line.outermost_result_package_id
            if not container:
                continue
            if line.result_package_id and line.result_package_id != container:
                line.result_package_id.package_dest_id = container
            elif not line.result_package_id:
                line.result_package_id = container
