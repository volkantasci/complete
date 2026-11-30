# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import UserError

PRODUCT_LABEL_FORMATS = [
    ("4x12", "4 x 12"),
    ("2x7", "2 x 7"),
    ("4x7", "4 x 7"),
    ("dymo", "Dymo"),
    ("zpl", "ZPL Labels"),
]

LOT_LABEL_FORMATS = [
    ("4x12_lots", "4 x 12 (One per lot/SN)"),
    ("4x12_units", "4 x 12 (One per unit)"),
    ("zpl_lots", "ZPL (One per lot/SN)"),
    ("zpl_units", "ZPL (One per unit)"),
]


class QualityPointTestType(models.Model):
    _name = "quality.point.test_type"
    _description = "Shop Floor Instruction Step Type"
    _order = "id"

    name = fields.Char(required=True, translate=True)
    technical_name = fields.Char(required=True, index=True)
    active = fields.Boolean(default=True)


class QualityPoint(models.Model):
    _name = "quality.point"
    _description = "Operation Instruction Step Template"
    _order = "sequence, id"

    name = fields.Char(
        string="Reference",
        default="/",
        copy=False,
        required=True,
        readonly=True,
    )
    title = fields.Char(string="Title")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    picking_type_ids = fields.Many2many(
        comodel_name="stock.picking.type",
        string="Operation Types",
        default=lambda self: self.env["stock.picking.type"].search(
            [("code", "=", "mrp_operation"), ("company_id", "=", self.env.company.id)]
        ),
    )
    product_ids = fields.Many2many(
        comodel_name="product.product",
        string="Products",
    )
    product_category_ids = fields.Many2many(
        comodel_name="product.category",
        string="Product Categories",
    )
    test_type_id = fields.Many2one(
        comodel_name="quality.point.test_type",
        string="Type",
        required=True,
        default=lambda self: self.env.ref(
            "mrp_workorder.test_type_instructions", raise_if_not_found=False
        ),
    )
    test_type = fields.Char(
        related="test_type_id.technical_name",
        readonly=True,
    )
    note = fields.Html(string="Instructions")
    worksheet_document = fields.Binary(string="Attachment", attachment=True)
    worksheet_filename = fields.Char(string="Attachment Filename")
    operation_id = fields.Many2one(
        comodel_name="mrp.routing.workcenter",
        string="Operation",
        ondelete="cascade",
        index=True,
    )
    bom_id = fields.Many2one(
        related="operation_id.bom_id",
        store=True,
        readonly=True,
    )
    is_workorder_step = fields.Boolean(
        string="Is Workorder Step",
        compute="_compute_is_workorder_step",
    )
    bom_line_id = fields.Many2one(
        comodel_name="mrp.bom.line",
        string="Component To Register",
        domain="[('bom_id', '=', bom_id)]",
        ondelete="set null",
    )
    byproduct_id = fields.Many2one(
        comodel_name="mrp.bom.byproduct",
        string="By-Product To Register",
        domain="[('bom_id', '=', bom_id)]",
        ondelete="set null",
    )
    product_label_format = fields.Selection(
        selection=PRODUCT_LABEL_FORMATS,
        string="Product Label Format",
        default="4x12",
    )
    lot_label_format = fields.Selection(
        selection=LOT_LABEL_FORMATS,
        string="Lot/SN Label Format",
        default="4x12_lots",
    )

    @api.depends("picking_type_ids.code", "operation_id")
    def _compute_is_workorder_step(self):
        for pt in self:
            if pt.operation_id:
                pt.is_workorder_step = True
            elif pt.picking_type_ids:
                pt.is_workorder_step = all(t.code == "mrp_operation" for t in pt.picking_type_ids)
            else:
                pt.is_workorder_step = False

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == "/":
                vals["name"] = seq.next_by_code("quality.point") or "QCP00001"
            if not vals.get("title"):
                tt = vals.get("test_type_id")
                if tt:
                    tt_rec = self.env["quality.point.test_type"].browse(tt)
                    vals["title"] = tt_rec.name or "Step"
        return super().create(vals_list)

    def _matches_production(self, production):
        self.ensure_one()
        if self.company_id and production.company_id and self.company_id != production.company_id:
            return False
        if self.product_ids and production.product_id not in self.product_ids:
            return False
        if self.product_category_ids:
            cat = production.product_id.categ_id
            matched = False
            while cat:
                if cat in self.product_category_ids:
                    matched = True
                    break
                cat = cat.parent_id
            if not matched:
                return False
        return True

    def action_view_worksheet_document(self):
        self.ensure_one()
        view = self.env.ref("mrp_workorder.view_sf_quality_point_worksheet_preview")
        return {
            "type": "ir.actions.act_window",
            "name": self.title or self.name or self.env._("Attachment"),
            "res_model": "quality.point",
            "res_id": self.id,
            "views": [[view.id, "form"]],
            "target": "new",
        }


class QualityCheck(models.Model):
    _name = "quality.check"
    _description = "Shop Floor Work Order Step"
    _order = "id"

    name = fields.Char(
        string="Reference",
        default="/",
        copy=False,
        required=True,
        readonly=True,
    )
    title = fields.Char(
        string="Title",
        compute="_compute_title",
        store=True,
        readonly=False,
    )
    point_id = fields.Many2one(
        comodel_name="quality.point",
        string="Step Template",
        ondelete="set null",
    )
    test_type_id = fields.Many2one(
        comodel_name="quality.point.test_type",
        string="Step Type",
        required=True,
        default=lambda self: self.env.ref(
            "mrp_workorder.test_type_instructions", raise_if_not_found=False
        ),
    )
    test_type = fields.Char(
        related="test_type_id.technical_name",
        readonly=True,
        store=True,
    )
    quality_state = fields.Selection(
        selection=[
            ("none", "To do"),
            ("pass", "Passed"),
            ("fail", "Failed"),
        ],
        string="Status",
        default="none",
        required=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
    )
    lot_ids = fields.Many2many(
        comodel_name="stock.lot",
        string="Lots/Serial Numbers",
    )
    note = fields.Html(string="Instructions")
    additional_note = fields.Text(string="Operator Notes")
    picture = fields.Binary(string="Picture", attachment=True)
    worksheet_document = fields.Binary(string="Worksheet Document", attachment=True)
    workorder_id = fields.Many2one(
        comodel_name="mrp.workorder",
        string="Work Order",
        ondelete="cascade",
        index=True,
    )
    workcenter_id = fields.Many2one(
        related="workorder_id.workcenter_id",
        store=True,
        readonly=True,
    )
    production_id = fields.Many2one(
        comodel_name="mrp.production",
        string="Manufacturing Order",
        ondelete="cascade",
        index=True,
    )
    product_tracking = fields.Selection(
        related="production_id.product_tracking",
        readonly=True,
    )
    previous_check_id = fields.Many2one(
        comodel_name="quality.check",
        string="Previous Step",
        ondelete="set null",
    )
    next_check_id = fields.Many2one(
        comodel_name="quality.check",
        string="Next Step",
        ondelete="set null",
    )
    move_id = fields.Many2one(
        comodel_name="stock.move",
        string="Component Move",
        ondelete="set null",
        index=True,
    )
    component_id = fields.Many2one(
        comodel_name="product.product",
        string="Component",
    )
    component_barcode = fields.Char(
        related="component_id.barcode",
        readonly=True,
    )
    component_uom_id = fields.Many2one(
        comodel_name="uom.uom",
        string="Component Unit",
    )
    component_tracking = fields.Selection(
        related="component_id.tracking",
        string="Component Tracking",
        readonly=True,
    )
    result = fields.Char(
        string="Result",
        compute="_compute_result",
    )
    finished_product_sequence = fields.Float(default=0.0)
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Operator",
    )
    product_label_format = fields.Selection(
        selection=PRODUCT_LABEL_FORMATS,
        string="Product Label Format",
        default="4x12",
    )
    lot_label_format = fields.Selection(
        selection=LOT_LABEL_FORMATS,
        string="Lot/SN Label Format",
        default="4x12_lots",
    )

    @api.depends("point_id.title", "component_id.display_name", "test_type_id.name")
    def _compute_title(self):
        for chk in self:
            if chk.title:
                continue
            if chk.point_id and chk.point_id.title:
                chk.title = chk.point_id.title
            elif chk.component_id:
                chk.title = chk.component_id.display_name
            elif chk.test_type_id:
                chk.title = chk.test_type_id.name
            else:
                chk.title = chk.name or "Step"

    @api.depends("quality_state", "lot_ids", "test_type")
    def _compute_result(self):
        for chk in self:
            if chk.test_type == "register_production" and chk.lot_ids:
                chk.result = ", ".join(chk.lot_ids.mapped("name"))
            elif chk.quality_state == "pass":
                chk.result = self.env._("Done")
            elif chk.quality_state == "fail":
                chk.result = self.env._("Failed")
            else:
                chk.result = ""

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == "/":
                vals["name"] = seq.next_by_code("quality.check") or "QC00001"
            if vals.get("point_id"):
                pt = self.env["quality.point"].browse(vals["point_id"])
                vals.setdefault("worksheet_document", pt.worksheet_document)
                vals.setdefault("note", pt.note)
                vals.setdefault("product_label_format", pt.product_label_format or "4x12")
                vals.setdefault("lot_label_format", pt.lot_label_format or "4x12_lots")
            if vals.get("workorder_id") and not vals.get("production_id"):
                wo = self.env["mrp.workorder"].browse(vals["workorder_id"])
                vals["production_id"] = wo.production_id.id
                vals.setdefault("product_id", wo.product_id.id)
                vals.setdefault("company_id", wo.company_id.id)
        return super().create(vals_list)

    def unlink(self):
        affected_wos = self.mapped("workorder_id")
        for chk in self:
            prev_c = chk.previous_check_id
            next_c = chk.next_check_id
            if prev_c and prev_c.exists():
                prev_c.next_check_id = (
                    next_c if (next_c and next_c.exists() and next_c != prev_c) else False
                )
            if next_c and next_c.exists():
                next_c.previous_check_id = (
                    prev_c if (prev_c and prev_c.exists() and prev_c != next_c) else False
                )
            if chk.workorder_id and chk.workorder_id.current_quality_check_id == chk:
                chk.workorder_id.current_quality_check_id = (
                    next_c
                    if (next_c and next_c.exists())
                    else prev_c
                    if (prev_c and prev_c.exists())
                    else False
                )
        res = super().unlink()
        for wo in affected_wos.exists():
            wo._advance_current_check()
        return res

    def ordered_checks(self):
        """Return recordset ordered strictly along previous_check_id -> next_check_id."""
        if not self:
            return self
        by_id = {c.id: c for c in self}
        heads = [c for c in self if not c.previous_check_id or c.previous_check_id.id not in by_id]
        ordered_ids = []
        seen = set()
        for head in sorted(heads, key=lambda r: r.id):
            cur = head
            while cur and cur.id in by_id and cur.id not in seen:
                ordered_ids.append(cur.id)
                seen.add(cur.id)
                cur = cur.next_check_id
        for c in self.sorted("id"):
            if c.id not in seen:
                ordered_ids.append(c.id)
                seen.add(c.id)
        return self.browse(ordered_ids)

    def _active_operator(self):
        emp_id = self.env["hr.employee"]._get_sf_session_owner_id()
        if emp_id:
            emp = self.env["hr.employee"].sudo().browse(emp_id).exists()
            if emp:
                return emp
        return self.env.user.employee_id

    def action_next(self):
        for chk in self:
            if chk.test_type == "picture" and not chk.picture:
                raise UserError(
                    self.env._(
                        "Please upload or capture an image before completing this picture step."
                    )
                )
            emp = chk._active_operator()
            vals = {"quality_state": "pass"}
            if emp:
                vals["employee_id"] = emp.id
            chk.write(vals)
            if chk.workorder_id:
                chk.workorder_id._advance_current_check(after_check=chk)
        return True

    def action_undo(self):
        for chk in self:
            chk.write({"quality_state": "none", "employee_id": False})
            if chk.workorder_id:
                chk.workorder_id.current_quality_check_id = chk.id
        return True

    def action_print(self):
        self.ensure_one()
        mo = self.production_id or self.workorder_id.production_id
        if self.test_type == "print_lot_label":
            lots = mo.lot_producing_ids if mo else self.lot_ids
            if not lots:
                raise UserError(
                    self.env._(
                        "Assign a lot or serial number to the finished product "
                        "before printing lot labels."
                    )
                )
            fmt_raw = self.lot_label_format or "4x12_lots"
            print_format = "zpl" if fmt_raw.startswith("zpl") else "4x12"
            per_unit = fmt_raw.endswith("_units")
            copies = max(1, int(round(mo.qty_producing or mo.product_qty or 1))) if per_unit else 1
            action = self.env["lot.label.layout"]._process_lot_labels(
                lots, print_format=print_format, custom_quantity=copies
            )
            self.action_next()
            return action

        if self.test_type == "print_product_label":
            fmt = self.product_label_format or "4x12"
            product = self.product_id or (mo.product_id if mo else False)
            if not product:
                raise UserError(self.env._("No product is linked to this label printing step."))
            wizard = self.env["quality.check.label.layout"].create(
                {
                    "product_ids": [product.id],
                    "print_format": fmt if fmt in ("dymo", "2x7", "4x7", "4x12", "zpl") else "4x12",
                    "custom_quantity": max(
                        1, int(round((mo.qty_producing or mo.product_qty or 1) if mo else 1))
                    ),
                    "with_price": False,
                }
            )
            action = wizard.process()
            self.action_next()
            return action

        self.action_next()
        return True

    def add_check_in_chain(self, notify_bom=True):
        """Splice this step into its work order chain right after the current check."""
        self.ensure_one()
        wo = self.workorder_id
        if not wo:
            return True
        ordered = wo.check_ids.filtered(lambda c: c.id != self.id).ordered_checks()
        anchor = (
            wo.current_quality_check_id
            if (wo.current_quality_check_id and wo.current_quality_check_id in ordered)
            else (ordered[-1] if ordered else False)
        )

        if anchor:
            old_next = anchor.next_check_id
            self.write(
                {
                    "previous_check_id": anchor.id,
                    "next_check_id": old_next.id if old_next else False,
                }
            )
            anchor.next_check_id = self.id
            if old_next:
                old_next.previous_check_id = self.id
        else:
            self.write({"previous_check_id": False, "next_check_id": False})

        wo._advance_current_check()

        if notify_bom and wo.production_id and wo.production_id.bom_id:
            body = Markup(
                "<p><strong>Shop Floor step proposal</strong> (%s / %s): "
                "added step <em>%s</em> (%s).</p>"
            ) % (
                wo.production_id.name,
                wo.name,
                self.title or self.name,
                self.test_type_id.name or "",
            )
            if self.note:
                body += Markup("<div>%s</div>") % Markup(self.note)
            wo.production_id.bom_id.message_post(body=body)
        return True
