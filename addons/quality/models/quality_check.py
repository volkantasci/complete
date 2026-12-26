# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class CompleteQualityCheck(models.Model):
    _name = "quality.check"
    _description = "Quality Inspection Record"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    def _default_team_id(self):
        return self.env["quality.alert.team"].search(
            [("company_id", "in", [self.env.company.id, False])],
            order="company_id asc, sequence asc, id asc",
            limit=1,
        )

    def _default_test_type_id(self):
        return self.env.ref("quality.test_type_passfail", raise_if_not_found=False)

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    title = fields.Char(string="Title", tracking=True)
    point_id = fields.Many2one("quality.point", string="Control Point", index=True)
    quality_state = fields.Selection(
        [("none", "To do"), ("pass", "Passed"), ("fail", "Failed")],
        string="Status",
        default="none",
        required=True,
        tracking=True,
        copy=False,
    )
    control_date = fields.Datetime(string="Checked Date", readonly=True, copy=False)
    user_id = fields.Many2one("res.users", string="Checked By", readonly=True, copy=False)

    product_id = fields.Many2one("product.product", string="Product", index=True)
    picking_id = fields.Many2one("stock.picking", string="Picking", index=True, ondelete="cascade")
    move_id = fields.Many2one("stock.move", string="Stock Move", index=True, ondelete="cascade")
    move_line_id = fields.Many2one(
        "stock.move.line", string="Move Line", index=True, ondelete="cascade"
    )
    lot_ids = fields.Many2many(
        "stock.lot",
        string="Lot/Serial",
    )
    lot_name = fields.Char(string="Lot/Serial Name", compute="_calc_lot_name")

    measure_on = fields.Selection(
        [
            ("operation", "Operation"),
            ("product", "Product"),
            ("move_line", "Quantity"),
        ],
        string="Control per",
        default="product",
        required=True,
        help=(
            "Operation inspects the entire transfer; Product inspects each product line; "
            "Quantity inspects individual lots."
        ),
    )
    test_type_id = fields.Many2one(
        "quality.point.test_type",
        string="Type",
        required=True,
        default=_default_test_type_id,
    )
    test_type = fields.Char(related="test_type_id.technical_name", readonly=True, store=True)

    measure = fields.Float(string="Measure", digits="Quality Tests", tracking=True)
    measure_success = fields.Selection(
        [("none", "No measure"), ("pass", "Pass"), ("fail", "Fail")],
        string="Measure Success",
        default="none",
        readonly=True,
        copy=False,
    )
    norm_unit = fields.Char(string="Unit", default="mm")
    picture = fields.Binary(string="Picture", attachment=True)
    note = fields.Html(string="Instructions")
    additional_note = fields.Text(
        string="Notes",
        help="Inspector remarks, deviations observed, or containment details.",
    )

    team_id = fields.Many2one(
        "quality.alert.team",
        string="Team",
        required=True,
        default=_default_team_id,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    partner_id = fields.Many2one("res.partner", string="Partner", index=True)

    qty_line = fields.Float(string="Line Quantity", compute="_calc_quantities")
    qty_to_test = fields.Float(string="Quantity to Test", compute="_calc_quantities")
    qty_tested = fields.Float(string="Quantity Tested")
    failure_location_id = fields.Many2one(
        "stock.location",
        string="Failure Location",
        domain=[("usage", "=", "internal")],
    )

    alert_ids = fields.One2many("quality.alert", "check_id", string="Alerts")
    alert_count = fields.Integer(string="Alert Count", compute="_calc_alert_count")
    quality_rate = fields.Float(
        string="Quality Rate (%)",
        compute="_calc_quality_rate",
        store=True,
        aggregator="avg",
    )

    spreadsheet_template_id = fields.Many2one(
        "quality.spreadsheet.template", string="Spreadsheet Template"
    )
    spreadsheet_id = fields.Many2one(
        "quality.check.spreadsheet", string="Quality Spreadsheet", copy=False
    )
    hide_picking_id = fields.Boolean(compute="_compute_hide_origin_fields")
    hide_production_id = fields.Boolean(compute="_compute_hide_origin_fields")
    hide_repair_id = fields.Boolean(compute="_compute_hide_origin_fields")
    allowed_product_ids = fields.Many2many(
        "product.product",
        compute="_compute_allowed_product_ids",
        string="Allowed Products",
    )
    warning_message = fields.Text(compute="_compute_feedback_messages", string="Warning")
    failure_message = fields.Html(
        related="point_id.failure_message", readonly=True, string="Failure Message"
    )

    def _should_hide_picking_id(self):
        self.ensure_one()
        return False

    def _should_hide_production_id(self):
        self.ensure_one()
        return True

    def _should_hide_repair_id(self):
        self.ensure_one()
        return True

    def _compute_hide_origin_fields(self):
        for chk in self:
            chk.hide_picking_id = chk._should_hide_picking_id()
            chk.hide_production_id = chk._should_hide_production_id()
            chk.hide_repair_id = chk._should_hide_repair_id()

    def _compute_allowed_product_ids(self):
        for chk in self:
            if chk.picking_id:
                chk.allowed_product_ids = chk.picking_id.move_ids.mapped("product_id")
            else:
                chk.allowed_product_ids = False

    @api.depends(
        "test_type",
        "measure",
        "point_id.tolerance_min",
        "point_id.tolerance_max",
        "point_id.norm_unit",
    )
    def _compute_feedback_messages(self):
        for chk in self:
            pt = chk.point_id
            if pt and chk.test_type == "measure":
                unit = f" {pt.norm_unit}" if pt.norm_unit else ""
                chk.warning_message = _(
                    "Measured value %(val).2f%(unit)s is outside the permitted interval "
                    "(%(lo).2f%(unit)s to %(hi).2f%(unit)s).",
                    val=chk.measure,
                    unit=unit,
                    lo=pt.tolerance_min,
                    hi=pt.tolerance_max,
                )
            else:
                chk.warning_message = False

    @api.depends("lot_ids", "move_line_id.lot_id", "move_line_id.lot_name")
    def _calc_lot_name(self):
        for chk in self:
            if chk.lot_ids:
                chk.lot_name = ", ".join(chk.lot_ids.mapped("name"))
            elif chk.move_line_id:
                chk.lot_name = chk.move_line_id.lot_id.name or chk.move_line_id.lot_name or ""
            else:
                chk.lot_name = ""

    def _compute_qty_line(self):
        for chk in self:
            if chk.move_line_id:
                chk.qty_line = chk.move_line_id.quantity
            elif chk.move_id:
                chk.qty_line = chk.move_id.quantity or chk.move_id.product_uom_qty
            else:
                chk.qty_line = 0.0

    @api.depends("move_line_id", "move_id", "point_id")
    def _calc_quantities(self):
        self._compute_qty_line()
        for chk in self:
            base_qty = chk.qty_line
            if (
                chk.point_id
                and chk.point_id.is_lot_tested_fractionally
                and chk.point_id.testing_percentage_within_lot > 0
            ):
                chk.qty_to_test = base_qty * (chk.point_id.testing_percentage_within_lot / 100.0)
            else:
                chk.qty_to_test = base_qty

    @api.depends("alert_ids")
    def _calc_alert_count(self):
        for chk in self:
            chk.alert_count = len(chk.alert_ids)

    @api.depends("quality_state")
    def _calc_quality_rate(self):
        for chk in self:
            if chk.quality_state == "pass":
                chk.quality_rate = 100.0
            elif chk.quality_state == "fail":
                chk.quality_rate = 0.0
            else:
                chk.quality_rate = 0.0

    @api.onchange("point_id")
    def _onchange_point_id(self):
        if self.point_id:
            pt = self.point_id
            self.title = self.title or pt.title or pt.name
            self.test_type_id = pt.test_type_id
            self.measure_on = pt.measure_on
            self.team_id = pt.team_id
            self.norm_unit = pt.norm_unit
            self.note = pt.note
            self.spreadsheet_template_id = pt.spreadsheet_template_id

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == _("New"):
                vals["name"] = seq.next_by_code("quality.check") or _("New")
            if vals.get("picking_id") and not vals.get("partner_id"):
                pick = self.env["stock.picking"].browse(vals["picking_id"])
                if pick.partner_id:
                    vals["partner_id"] = pick.partner_id.id
            if vals.get("point_id"):
                pt = self.env["quality.point"].browse(vals["point_id"])
                vals.setdefault("title", pt.title or pt.name)
                vals.setdefault("test_type_id", pt.test_type_id.id)
                vals.setdefault("team_id", pt.team_id.id)
                vals.setdefault("measure_on", pt.measure_on)
                vals.setdefault("norm_unit", pt.norm_unit)
                vals.setdefault("note", pt.note)
        return super().create(vals_list)

    def _measure_passes(self):
        self.ensure_one()
        if not self.point_id:
            return True
        low_cmp = float_compare(self.measure, self.point_id.tolerance_min, precision_digits=4)
        high_cmp = float_compare(self.measure, self.point_id.tolerance_max, precision_digits=4)
        return low_cmp >= 0 and high_cmp <= 0

    def do_pass(self):
        for chk in self:
            if chk.test_type == "picture" and not chk.picture:
                raise UserError(
                    _("Upload a photo before marking this picture inspection as passed.")
                )
            vals = {
                "quality_state": "pass",
                "user_id": self.env.user.id,
                "control_date": fields.Datetime.now(),
            }
            if chk.test_type == "measure":
                vals["measure_success"] = "pass"
            chk.write(vals)
        return True

    def do_fail(self):
        for chk in self:
            vals = {
                "quality_state": "fail",
                "user_id": self.env.user.id,
                "control_date": fields.Datetime.now(),
            }
            if chk.test_type == "measure":
                vals["measure_success"] = "fail"
            chk.write(vals)
        return True

    def do_measure(self):
        self.ensure_one()
        if self._measure_passes():
            return self.do_pass()
        self.do_fail()
        if "quality.check.wizard" in self.env:
            wiz = self.env["quality.check.wizard"].create(
                {
                    "check_ids": [(6, 0, [self.id])],
                    "current_check_id": self.id,
                    "position_current_check": 1,
                }
            )
            return wiz._open_failure_popup()
        return True

    def _open_alert_action(self, single_id=False):
        act = {
            "type": "ir.actions.act_window",
            "name": _("Quality Alert") if single_id else _("Quality Alerts"),
            "res_model": "quality.alert",
            "view_mode": "form" if single_id else "kanban,list,form",
        }
        if single_id:
            act["res_id"] = single_id
        else:
            act["domain"] = [("id", "in", self.alert_ids.ids)]
            act["context"] = {"default_check_id": self.id, "default_team_id": self.team_id.id}
        return act

    def do_alert(self):
        self.ensure_one()
        alert = self.env["quality.alert"].create(
            {
                "title": self.title or self.name,
                "product_id": self.product_id.id,
                "lot_ids": [(6, 0, self.lot_ids.ids)],
                "picking_id": self.picking_id.id,
                "check_id": self.id,
                "team_id": self.team_id.id,
                "company_id": self.company_id.id,
                "partner_id": self.partner_id.id,
                "user_id": self.env.user.id,
            }
        )
        return self._open_alert_action(single_id=alert.id)

    def action_see_alerts(self):
        self.ensure_one()
        if len(self.alert_ids) == 1:
            return self._open_alert_action(single_id=self.alert_ids.id)
        return self._open_alert_action()

    @staticmethod
    def _quality_wizard_order_key(checks):
        """Deterministic wizard order: control-point sequence, then creation order."""
        return checks.sorted(key=lambda chk: (chk.point_id.sequence or 0, chk.id or 0))

    def _get_quality_wizard_checks(self):
        """Checks the multi-check wizard walks through, in sequence order."""
        checks = self.filtered(lambda c: c.quality_state == "none") or self
        return self._quality_wizard_order_key(checks)

    def _get_quality_wizard_current(self, ordered):
        """Check the wizard opens on: the given current check, else the first."""
        context = self.env.context
        candidates = [context.get("current_check_id"), context.get("default_current_check_id")]
        if context.get("active_model") == "quality.check":
            candidates.insert(0, context.get("active_id"))
        for candidate in candidates:
            current = ordered.filtered(lambda chk, target=candidate: chk.id == target)
            if current:
                return current[:1]
        return ordered[:1]

    def action_open_quality_check_wizard(self):
        ordered = self._get_quality_wizard_checks()
        if not ordered or "quality.check.wizard" not in self.env:
            return False
        current = self._get_quality_wizard_current(ordered)
        position = ordered.ids.index(current.id) + 1
        wiz = self.env["quality.check.wizard"].create(
            {
                "check_ids": [(6, 0, ordered.ids)],
                "current_check_id": current.id,
                "position_current_check": position,
            }
        )
        return wiz._open_step_popup()

    def action_open_spreadsheet(self):
        self.ensure_one()
        if not self.spreadsheet_id:
            tpl = self.spreadsheet_template_id
            ss = self.env["quality.check.spreadsheet"].create(
                {
                    "name": f"{self.name} - {tpl.name}" if tpl else self.name,
                    "company_id": self.company_id.id,
                    "template_id": tpl.id if tpl else False,
                    "check_cell": (tpl.check_cell if tpl else False) or "A1",
                    "spreadsheet_data": tpl.spreadsheet_data if tpl else "{}",
                }
            )
            self.spreadsheet_id = ss
        return self.spreadsheet_id.action_open_spreadsheet()

    def _can_move_to_failure_location(self):
        self.ensure_one()
        return bool(self.move_line_id or self.move_id)

    def _move_to_failure_location_operation(self, failure_location_id):
        self.ensure_one()
        return False

    def _move_to_failure_location_product(self, failure_location_id, qty_failed=0.0):
        self.ensure_one()
        return False

    def _move_to_failure_location(self, failure_location_id, qty_failed=0.0):
        self.ensure_one()
        if not failure_location_id:
            return False
        self.failure_location_id = failure_location_id
        if self.measure_on == "operation":
            if self._move_to_failure_location_operation(failure_location_id):
                return True
        elif self._move_to_failure_location_product(failure_location_id, qty_failed=qty_failed):
            return True
        line = self.move_line_id
        if not line and self.move_id:
            line = self.move_id.move_line_ids[:1]
        if not line:
            return False
        failed_qty = qty_failed or line.quantity
        if 0 < failed_qty < line.quantity:
            remainder = line.quantity - failed_qty
            line.quantity = remainder
            line.copy(
                {
                    "quantity": failed_qty,
                    "location_dest_id": failure_location_id,
                }
            )
        else:
            line.location_dest_id = failure_location_id
        return True
