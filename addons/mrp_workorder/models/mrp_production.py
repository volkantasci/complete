# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

STATE_COLOR_MAP = {
    "draft": 0,
    "cancel": 1,
    "progress": 3,
    "confirmed": 4,
    "to_close": 5,
    "done": 10,
}


def _generate_sample_worksheet_pdf(title_text, body_lines):
    """Build a crisp single-page technical worksheet PDF for sample Shop Floor steps."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        w, h = A4
        c.setTitle(title_text)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(54, h - 72, title_text)
        c.setLineWidth(1.0)
        c.line(54, h - 84, w - 54, h - 84)

        # Clean line-art table assembly diagram
        c.setLineWidth(1.4)
        c.rect(130, h - 380, 320, 140)
        c.line(130, h - 380, 130, h - 480)
        c.line(450, h - 380, 450, h - 480)
        c.line(165, h - 240, 165, h - 310)
        c.line(415, h - 240, 415, h - 310)
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(290, h - 305, "TABLE FRAME - 4x CORNER BRACKETS")

        c.setFont("Helvetica", 12)
        y = h - 530
        for idx, line in enumerate(body_lines, start=1):
            c.drawString(54, y, f"{idx}. {line}")
            y -= 22
        c.showPage()
        c.save()
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        minimal = (
            b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
            b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
            b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>endobj\n"
            b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
            b"0000000058 00000 n \n0000000115 00000 n \n"
            b"trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n187\n%%EOF\n"
        )
        return base64.b64encode(minimal).decode("ascii")


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    check_ids = fields.One2many(
        comodel_name="quality.check",
        inverse_name="production_id",
        string="Operation Steps",
    )
    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        string="Active Operators",
        compute="_compute_employee_ids",
    )
    picking_type_auto_close = fields.Boolean(
        related="picking_type_id.auto_close_production",
        readonly=True,
    )
    state_color = fields.Integer(
        string="State Color",
        compute="_compute_state_color",
    )

    @api.depends("workorder_ids.employee_ids")
    def _compute_employee_ids(self):
        for mo in self:
            mo.employee_ids = mo.workorder_ids.mapped("employee_ids")

    @api.depends("state")
    def _compute_state_color(self):
        for mo in self:
            mo.state_color = STATE_COLOR_MAP.get(mo.state, 0)

    def action_confirm(self):
        res = super().action_confirm()
        for mo in self:
            mo.workorder_ids._create_checks()
        return res

    def _action_confirm_mo_backorders(self):
        res = super()._action_confirm_mo_backorders()
        for mo in self:
            mo.workorder_ids._create_checks()
        return res

    def write(self, vals):
        res = super().write(vals)
        if "lot_producing_ids" in vals:
            for mo in self:
                lots = mo.lot_producing_ids
                target_checks = (mo.check_ids | mo.workorder_ids.mapped("check_ids")).filtered(
                    lambda c: c.test_type in ("register_production", "print_lot_label")
                )
                if target_checks:
                    target_checks.write({"lot_ids": [Command.set(lots.ids)]})
        return res

    def pre_button_mark_done(self):
        self.workorder_ids.verify_quality_checks()
        return super().pre_button_mark_done()

    def action_open_shop_floor(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("mrp_workorder.action_mrp_display")
        params = dict(action.get("params") or {})
        params.update(
            {
                "workcenter_id": 0,
                "production_id": self.id,
                "search_mo_name": self.name,
                "clear_ready_filter": True,
                "include_blocked": True,
            }
        )
        action["params"] = params
        action["context"] = {
            "workcenter_id": 0,
            "production_id": self.id,
            "search_mo_name": self.name,
            "search_default_filter_ready": False,
            "search_default_ready": True,
            "search_default_progress": True,
            "search_default_blocked": True,
        }
        return action

    def action_add_component(self):
        self.ensure_one()
        action = self.with_context(child_field="move_raw_ids").action_add_from_catalog()
        action["target"] = "new"
        ctx = dict(action.get("context") or {})
        ctx.update(
            {
                "dialog_size": "extra-large",
                "from_shop_floor": True,
                "additional": True,
            }
        )
        action["context"] = ctx
        return action

    def action_add_byproduct(self):
        self.ensure_one()
        action = self.with_context(child_field="move_byproduct_ids").action_add_from_catalog()
        action["target"] = "new"
        ctx = dict(action.get("context") or {})
        ctx.update(
            {
                "dialog_size": "extra-large",
                "from_shop_floor": True,
                "additional": True,
            }
        )
        action["context"] = ctx
        return action

    def action_add_workorder(self):
        self.ensure_one()
        view = self.env.ref("mrp_workorder.view_sf_additional_workorder_form")
        last_wo = self.workorder_ids.filtered(lambda w: w.state != "cancel").sorted("sequence")[-1:]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Add Work Order"),
            "res_model": "mrp_production.additional.workorder",
            "views": [[view.id, "form"]],
            "target": "new",
            "context": {
                "default_production_id": self.id,
                "default_blocked_by_workorder_id": last_wo.id if last_wo else False,
            },
        }

    def action_log_note(self):
        self.ensure_one()
        view = self.env.ref("mrp_workorder.mrp_production_view_form_log_note")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Notes"),
            "res_model": "mrp.production",
            "res_id": self.id,
            "views": [[view.id, "form"]],
            "target": "new",
        }

    @api.model
    def can_load_samples(self):
        return self.search_count([]) == 0

    @api.model
    def action_load_samples(self):
        if self.search_count([]) > 0:
            raise UserError(
                self.env._("Sample orders can only be created when no manufacturing orders exist.")
            )
        company = self.env.company
        Product = self.env["product.product"]
        Workcenter = self.env["mrp.workcenter"]
        Bom = self.env["mrp.bom"]
        Operation = self.env["mrp.routing.workcenter"]
        Point = self.env["quality.point"]
        Quant = self.env["stock.quant"]
        Lot = self.env["stock.lot"]

        # Ensure routings are enabled so workcenters and steps appear cleanly
        if not self.env.user.has_group("mrp.group_mrp_routings"):
            Workcenter.action_enable_routings()

        wc = Workcenter.search([("company_id", "in", [company.id, False])], limit=1)
        if not wc:
            wc = Workcenter.create({"name": "Assembly 1", "code": "ASM1", "company_id": company.id})

        table_prod = Product.create(
            {
                "name": "Sample Workshop Table",
                "default_code": "SF_TABLE",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        top_prod = Product.create(
            {
                "name": "Sample Table Top",
                "default_code": "SF_TOP",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        leg_prod = Product.create(
            {
                "name": "Sample Table Leg",
                "default_code": "SF_LEG",
                "is_storable": True,
            }
        )

        stock_loc = (
            self.env["stock.warehouse"]
            .search([("company_id", "=", company.id)], limit=1)
            .lot_stock_id
        )
        if stock_loc:
            top_lot = Lot.create(
                {"name": "SN-TOP-001", "product_id": top_prod.id, "company_id": company.id}
            )
            Quant._update_available_quantity(top_prod, stock_loc, 1.0, lot_id=top_lot)
            Quant._update_available_quantity(leg_prod, stock_loc, 8.0)

        bom = Bom.create(
            {
                "product_tmpl_id": table_prod.product_tmpl_id.id,
                "product_id": table_prod.id,
                "product_qty": 1.0,
                "company_id": company.id,
                "bom_line_ids": [
                    Command.create({"product_id": top_prod.id, "product_qty": 1.0}),
                    Command.create({"product_id": leg_prod.id, "product_qty": 4.0}),
                ],
            }
        )
        top_line = bom.bom_line_ids.filtered(lambda ln: ln.product_id == top_prod)[:1]
        leg_line = bom.bom_line_ids.filtered(lambda ln: ln.product_id == leg_prod)[:1]

        op = Operation.create(
            {
                "name": "Assembly",
                "bom_id": bom.id,
                "workcenter_id": wc.id,
                "time_cycle_manual": 30.0,
            }
        )

        pdf_b64 = _generate_sample_worksheet_pdf(
            "Sample Table Assembly Sheet",
            [
                "Verify surface finish on the tabletop before fastening.",
                "Align all four corner legs and tighten bolts evenly.",
                "Confirm stability on a flat workbench surface.",
            ],
        )

        tt_reg_prod = self.env.ref("mrp_workorder.test_type_register_production")
        tt_pic = self.env.ref("mrp_workorder.test_type_picture")
        tt_comp = self.env.ref("mrp_workorder.test_type_register_consumed_materials")
        tt_instr = self.env.ref("mrp_workorder.test_type_instructions")
        tt_print = self.env.ref("mrp_workorder.test_type_print_product_label")

        Point.create(
            [
                {
                    "sequence": 10,
                    "title": "Generate Serial Number",
                    "operation_id": op.id,
                    "test_type_id": tt_reg_prod.id,
                    "note": "<p>Assign a serial number for the finished table.</p>",
                },
                {
                    "sequence": 20,
                    "title": "Capture Finished Photo",
                    "operation_id": op.id,
                    "test_type_id": tt_pic.id,
                    "note": "<p>Take a clear photo confirming the serial tag placement.</p>",
                },
                {
                    "sequence": 30,
                    "title": "Register Component: Table Top",
                    "operation_id": op.id,
                    "test_type_id": tt_comp.id,
                    "bom_line_id": top_line.id,
                    "note": "<p>Scan or select the serial number for the table top.</p>",
                },
                {
                    "sequence": 40,
                    "title": "Attach Four Legs",
                    "operation_id": op.id,
                    "test_type_id": tt_instr.id,
                    "note": "<p>Fasten each leg securely using the drawing attached below.</p>",
                    "worksheet_document": pdf_b64,
                    "worksheet_filename": "sample-table-assembly.pdf",
                },
                {
                    "sequence": 50,
                    "title": "Register Component: Table Legs",
                    "operation_id": op.id,
                    "test_type_id": tt_comp.id,
                    "bom_line_id": leg_line.id,
                    "note": "<p>Confirm consumption of 4 table legs.</p>",
                },
                {
                    "sequence": 60,
                    "title": "Print Product Label",
                    "operation_id": op.id,
                    "test_type_id": tt_print.id,
                },
            ]
        )

        mo = self.create(
            {
                "product_id": table_prod.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
                "company_id": company.id,
                "priority": "1",
                "note": "<p>Check veneer alignment prior to leg installation.</p>",
            }
        )
        mo.action_confirm()
        mo.action_assign()
        return {"production_id": mo.id, "workcenter_id": wc.id}
