# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockPickingTypeBarcode(models.Model):
    _inherit = "stock.picking.type"

    barcode_allow_extra_product = fields.Boolean(
        string="Allow extra products",
        default=True,
        help="Permit operators to add unreserved products while scanning a planned transfer.",
    )
    restrict_scan_source_location = fields.Selection(
        selection=[
            ("no", "Optional Scan"),
            ("mandatory", "Mandatory Scan"),
        ],
        string="Source Location",
        required=True,
        default="no",
        help="Require scanning a source location before lines in that location can be picked.",
    )
    restrict_scan_product = fields.Boolean(
        string="Product",
        default=False,
        help="Require scanning a product barcode before editing or incrementing its line.",
    )
    restrict_scan_tracking_number = fields.Selection(
        selection=[
            ("optional", "Optional Scan"),
            ("mandatory", "Mandatory Scan"),
        ],
        string="Lot/Serial",
        required=True,
        default="optional",
        help="Control whether operators must scan tracking numbers for tracked products.",
    )
    restrict_put_in_pack = fields.Selection(
        selection=[
            ("mandatory", "After each product"),
            ("optional", "After group of products"),
            ("no", "No"),
        ],
        string="Put in Pack",
        required=True,
        default="optional",
        help="Choose when operators pack picked lines into a package.",
    )
    restrict_scan_dest_location = fields.Selection(
        selection=[
            ("mandatory", "After each product"),
            ("optional", "After group of products"),
            ("no", "No"),
        ],
        string="Destination Location",
        required=True,
        default="optional",
        help="Choose when operators scan a destination location for picked items.",
    )
    barcode_validation_full = fields.Boolean(
        string="Allow full picking validation",
        default=True,
        help="Permit validating a transfer even before individual items have been scanned.",
    )
    barcode_validation_all_product_packed = fields.Boolean(
        string="Force all products to be packed",
        default=False,
        help="Require every processed line to belong to a destination package before validation.",
    )
    barcode_validation_after_dest_location = fields.Boolean(
        string="Force a destination for all products",
        default=False,
        help="Require every processed line to receive a scanned destination before validation.",
    )
    show_reserved_sns = fields.Boolean(
        string="Show reserved lots/SN",
        default=False,
        help="Reveal pre-reserved tracking numbers on lines prior to scanning.",
    )
    group_lines_by_product = fields.Boolean(
        string="Group batch lines",
        default=False,
        help="Combine identical product lines at the same location during batch operations.",
    )
    barcode_default_snln_generation = fields.Selection(
        selection=[
            ("only_one", "Single Lot/Serial"),
            ("all", "Generate All"),
        ],
        string="Default Tracking Generation",
        default="only_one",
    )
    is_barcode_picking_type = fields.Boolean(
        compute="_compute_cb_barcode_helpers",
    )
    show_barcode_validation = fields.Boolean(
        compute="_compute_cb_barcode_helpers",
    )
    instructions_preview = fields.Html(
        string="Instructions Preview",
        compute="_compute_cb_instructions_preview",
        sanitize=False,
    )

    @api.onchange("restrict_scan_product")
    def _onchange_cb_restrict_scan_product(self):
        if self.restrict_scan_product:
            self.barcode_validation_full = False

    @api.constrains("code", "restrict_scan_source_location", "restrict_scan_dest_location")
    def _check_cb_internal_location_scan_combo(self):
        for ptype in self:
            if (
                ptype.code == "internal"
                and ptype.restrict_scan_source_location == "mandatory"
                and ptype.restrict_scan_dest_location == "optional"
            ):
                raise ValidationError(
                    _(
                        "Internal transfers with a mandatory source location scan cannot use "
                        "grouped destination scanning. Pick either 'After each product' or 'No'."
                    )
                )

    def _cb_is_barcode_code(self):
        return self.code in ("incoming", "outgoing", "internal")

    @api.depends(
        "code",
        "restrict_scan_product",
        "restrict_put_in_pack",
        "restrict_scan_dest_location",
    )
    def _compute_cb_barcode_helpers(self):
        has_locations = self.env.user.has_group("stock.group_stock_multi_locations")
        has_packages = self.env.user.has_group("stock.group_tracking_lot")
        for ptype in self:
            ptype.is_barcode_picking_type = ptype._cb_is_barcode_code()
            can_show_full = not ptype.restrict_scan_product
            can_show_pack = has_packages and ptype.restrict_put_in_pack == "optional"
            can_show_dest = (
                has_locations
                and ptype.code not in ("outgoing", "mrp_operation")
                and ptype.restrict_scan_dest_location == "optional"
            )
            ptype.show_barcode_validation = bool(can_show_full or can_show_pack or can_show_dest)

    def _cb_instruction_step_titles(self):
        self.ensure_one()
        return {
            "source": _("Scan the source location"),
            "product": _("Scan a product"),
            "lot": _("Scan a lot or serial number for tracked items"),
            "repeat": _("Repeat for additional tracked quantities"),
            "pack": _("Scan a destination package or tap Put In Pack"),
            "dest": _("Scan the destination location"),
            "validate": _("Validate the completed transfer"),
        }

    @api.depends(
        "code",
        "restrict_scan_source_location",
        "restrict_scan_product",
        "restrict_scan_tracking_number",
        "restrict_put_in_pack",
        "restrict_scan_dest_location",
        "barcode_validation_full",
        "barcode_validation_all_product_packed",
        "barcode_validation_after_dest_location",
        "use_create_lots",
        "use_existing_lots",
    )
    def _compute_cb_instructions_preview(self):
        has_locations = self.env.user.has_group("stock.group_stock_multi_locations")
        has_lots = self.env.user.has_group("stock.group_production_lot")
        has_packages = self.env.user.has_group("stock.group_tracking_lot")
        for ptype in self:
            titles = ptype._cb_instruction_step_titles()
            steps = []
            if has_locations and ptype.code != "incoming":
                mandatory = ptype.restrict_scan_source_location == "mandatory"
                steps.append({
                    "title": titles["source"],
                    "optional": not mandatory,
                    "alts": [],
                })
            prod_alts = []
            if has_packages:
                prod_alts.append(_("Scan an existing package to move its contents"))
            if has_locations and ptype.code != "incoming":
                prod_alts.append(_("Scan another source location"))
            steps.append({
                "title": titles["product"],
                "optional": not ptype.restrict_scan_product,
                "alts": prod_alts,
            })
            if has_lots and (ptype.use_create_lots or ptype.use_existing_lots):
                lot_mandatory = ptype.restrict_scan_tracking_number == "mandatory"
                steps.append({
                    "title": titles["lot"],
                    "optional": not lot_mandatory,
                    "alts": [],
                })
                more_alts = []
                if has_packages and ptype.restrict_put_in_pack != "no":
                    more_alts.append(_("Pack items into a destination package when ready"))
                steps.append({
                    "title": titles["repeat"],
                    "optional": True,
                    "alts": more_alts,
                })
            if has_packages and ptype.restrict_put_in_pack != "no":
                pack_mandatory = (
                    ptype.restrict_put_in_pack == "mandatory"
                    or ptype.barcode_validation_all_product_packed
                )
                steps.append({
                    "title": titles["pack"],
                    "optional": not pack_mandatory,
                    "alts": [],
                })
            if (
                has_locations
                and ptype.code not in ("outgoing", "mrp_operation")
                and ptype.restrict_scan_dest_location != "no"
            ):
                dest_mandatory = (
                    ptype.restrict_scan_dest_location == "mandatory"
                    or ptype.barcode_validation_after_dest_location
                )
                steps.append({
                    "title": titles["dest"],
                    "optional": not dest_mandatory,
                    "alts": [],
                })
            steps.append({
                "title": titles["validate"],
                "optional": False,
                "alts": [],
            })

            items_html = []
            for idx, step in enumerate(steps, start=1):
                opt_tag = (
                    Markup(' <span class="text-muted fw-normal">(%s)</span>') % _("optional")
                    if step["optional"]
                    else Markup("")
                )
                alt_block = Markup("")
                if step["alts"]:
                    alt_lines = Markup("<br/>").join(escape(a) for a in step["alts"])
                    alt_block = (
                        Markup(
                            '<div class="text-muted small mt-1">'
                            '<div>%s</div><div>%s</div></div>'
                        )
                        % (_("Alternative:"), alt_lines)
                    )
                items_html.append(
                    Markup(
                        '<div class="d-flex align-items-start gap-3 mb-3">'
                        '<span class="o_cb_step_badge">%s</span>'
                        '<div><div class="fw-bold">%s%s</div>%s</div>'
                        '</div>'
                    )
                    % (idx, escape(step["title"]), opt_tag, alt_block)
                )
            wrapper = Markup('<div class="o_cb_instructions_preview">%s</div>')
            ptype.instructions_preview = wrapper % Markup("").join(items_html)

    def action_open_barcode_picking_list(self):
        """Open the Picking List titled with this operation type and only To Do / Ready chips."""
        self.ensure_one()
        action = self.env.ref("stock_barcode.stock_picking_action_kanban").read()[0]
        action["name"] = self.display_name
        action["display_name"] = self.display_name
        action["domain"] = [("picking_type_id", "=", self.id)]
        action["context"] = {
            "default_picking_type_id": self.id,
            "search_default_to_do_transfers": 1,
            "search_default_available": 1,
        }
        return action

    def get_action_picking_tree_ready_kanban(self):
        return self.action_open_barcode_picking_list()
