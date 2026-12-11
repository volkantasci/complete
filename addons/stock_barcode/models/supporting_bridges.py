# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools.binary import BinaryBytes


class ProductProductBarcode(models.Model):
    _inherit = "product.product"
    _barcode_field = "barcode"

    has_image = fields.Boolean(compute="_compute_cb_has_image")

    def _get_fields_stock_barcode(self):
        return ["name", "default_code", "barcode", "uom_id", "tracking", "is_storable"]

    @api.depends("image_128")
    def _compute_cb_has_image(self):
        for prod in self:
            prod.has_image = bool(prod.image_128)

    @api.model
    def _cb_find_by_barcode(self, code):
        """Find product by exact barcode, GS1 zero-padded GTIN, OCA multi-barcode, or code."""
        code = (code or "").strip()
        if not code:
            return self.browse()
        candidates = [code]
        if code.isdigit():
            stripped = code.lstrip("0")
            if stripped and stripped != code:
                candidates.append(stripped)
            for length in (12, 13, 14):
                padded = stripped.zfill(length) if stripped else code.zfill(length)
                if padded not in candidates:
                    candidates.append(padded)
        prod = self.search([("barcode", "in", candidates)], limit=1)
        if prod:
            return prod
        if "product.barcode" in self.env:
            extra = self.env["product.barcode"].search([("name", "in", candidates)], limit=1)
            if extra and extra.product_id:
                return extra.product_id
        return self.search([("default_code", "=", code)], limit=1)


class StockLocationBarcode(models.Model):
    _inherit = "stock.location"
    _barcode_field = "barcode"

    barcode_img = fields.Binary(
        string="Barcode Preview",
        compute="_compute_cb_barcode_img",
    )

    @api.depends("barcode")
    def _compute_cb_barcode_img(self):
        report_model = self.env["ir.actions.report"]
        for loc in self:
            if not loc.barcode:
                loc.barcode_img = False
                continue
            img_val = False
            for hr in (1, 0):
                try:
                    png_bytes = report_model.barcode(
                        "Code128", loc.barcode, width=300, height=100, humanreadable=hr
                    )
                    if png_bytes:
                        img_val = BinaryBytes(png_bytes, filename=f"{loc.barcode}.png")
                        break
                except Exception:
                    continue
            if not img_val:
                try:
                    from reportlab.graphics import renderSVG
                    from reportlab.graphics.barcode import createBarcodeDrawing

                    drawing = createBarcodeDrawing(
                        "Code128", value=loc.barcode, width=300, height=100
                    )
                    svg_bytes = renderSVG.drawToString(drawing).encode("utf-8")
                    img_val = BinaryBytes(svg_bytes, filename=f"{loc.barcode}.svg")
                except Exception:
                    img_val = False
            loc.barcode_img = img_val

    def get_counted_quant_data_records(self):
        """Return existing quants in this location for Count Entire Locations mode."""
        self.ensure_one()
        quants = self.env["stock.quant"].search([
            ("location_id", "child_of", self.id),
            ("company_id", "in", self.env.companies.ids),
        ])
        return quants._cb_serialize_quants()


class StockPackageBarcode(models.Model):
    _inherit = "stock.package"
    _barcode_field = "name"

    @api.model
    def action_create_from_barcode(self, vals):
        pkg = self.create(vals or {})
        return {"id": pkg.id, "name": pkg.name, "package_type_id": pkg.package_type_id.id or False}

    @api.model
    def _get_usable_packages(self):
        limit = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("stock_barcode.usable_packages_limit", 3000)
            or 3000
        )
        return self.search(
            [
                ("location_id", "=", False),
                ("company_id", "in", [False] + self.env.companies.ids),
            ],
            limit=limit,
        )


class StockPackageTypeBarcode(models.Model):
    _inherit = "stock.package.type"
    _barcode_field = "barcode"


class StockLotBarcode(models.Model):
    _inherit = "stock.lot"
    _barcode_field = "name"

    def _get_fields_stock_barcode(self):
        return ["name", "product_id", "ref", "company_id"]


class ResPartnerBarcode(models.Model):
    _inherit = "res.partner"
    _barcode_field = "barcode"


class StockBackorderConfirmationBarcode(models.TransientModel):
    _inherit = "stock.backorder.confirmation"

    def process(self):
        res = super().process()
        if self.env.context.get("from_stock_barcode"):
            return {"type": "ir.actions.act_window_close", "infos": {"validated": True}}
        return res

    def process_cancel_backorder(self):
        res = super().process_cancel_backorder()
        if self.env.context.get("from_stock_barcode"):
            return {"type": "ir.actions.act_window_close", "infos": {"validated": True}}
        return res
