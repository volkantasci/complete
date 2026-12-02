# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math
import random
from datetime import timedelta

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models


class CompleteQualityPointTestType(models.Model):
    _name = "quality.point.test_type"
    _description = "Quality Inspection Test Kind"
    _order = "id"

    name = fields.Char(string="Name", required=True, translate=True)
    technical_name = fields.Char(string="Technical Name", required=True, index=True)
    active = fields.Boolean(default=True)


class CompleteQualityPoint(models.Model):
    _name = "quality.point"
    _description = "Quality Inspection Control Point"
    _inherit = ["mail.thread"]
    _order = "sequence, id"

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
    title = fields.Char(string="Title", translate=True)
    active = fields.Boolean(default=True, tracking=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    team_id = fields.Many2one(
        "quality.alert.team",
        string="Team",
        required=True,
        default=_default_team_id,
        tracking=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        tracking=True,
    )
    apply_to = fields.Selection(
        [("products", "Products"), ("categories", "Categories")],
        string="Apply to",
        default="products",
        required=True,
    )
    product_ids = fields.Many2many(
        "product.product",
        "quality_point_product_rel",
        "point_id",
        "product_id",
        string="Products",
    )
    product_category_ids = fields.Many2many(
        "product.category",
        "quality_point_category_rel",
        "point_id",
        "category_id",
        string="Categories",
    )
    picking_type_ids = fields.Many2many(
        "stock.picking.type",
        "quality_point_picking_type_rel",
        "point_id",
        "picking_type_id",
        string="Operations",
        required=True,
    )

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
            "Defines whether a quality check is generated per transfer operation, "
            "per product, or per individual lot/quantity."
        ),
    )
    measure_frequency_type = fields.Selection(
        [
            ("all", "All"),
            ("random", "Randomly"),
            ("periodical", "Periodically"),
            ("on_demand", "On-demand"),
        ],
        string="Control Frequency",
        default="all",
        required=True,
    )
    measure_frequency_value = fields.Float(string="Percentage (%)", default=10.0)
    measure_frequency_unit_value = fields.Integer(string="Every", default=1)
    measure_frequency_unit = fields.Selection(
        [("day", "Days"), ("week", "Weeks"), ("month", "Months")],
        string="Frequency Unit",
        default="day",
    )
    is_lot_tested_fractionally = fields.Boolean(string="Partial Testing")
    testing_percentage_within_lot = fields.Float(string="Partial Test %", default=100.0)

    test_type_id = fields.Many2one(
        "quality.point.test_type",
        string="Type",
        required=True,
        default=_default_test_type_id,
        tracking=True,
    )
    test_type = fields.Char(related="test_type_id.technical_name", readonly=True)

    norm = fields.Float(string="Norm", digits="Quality Tests")
    norm_unit = fields.Char(string="Unit of Measure", default="mm")
    tolerance_min = fields.Float(string="Min Tolerance", digits="Quality Tests")
    tolerance_max = fields.Float(string="Max Tolerance", digits="Quality Tests")

    spreadsheet_template_id = fields.Many2one(
        "quality.spreadsheet.template", string="Spreadsheet Template"
    )
    spreadsheet_check_cell = fields.Char(
        string="Success Cell",
        compute="_calc_ss_cell",
        store=True,
        readonly=False,
    )
    failure_location_ids = fields.Many2many(
        "stock.location",
        "quality_point_failure_loc_rel",
        "point_id",
        "location_id",
        string="Failure Locations",
        domain=[("usage", "=", "internal")],
    )

    note = fields.Html(string="Instructions")
    failure_message = fields.Html(string="Message If Failure")
    reason = fields.Html(string="Notes")

    check_ids = fields.One2many("quality.check", "point_id", string="Quality Checks")
    check_count = fields.Integer(string="Check Count", compute="_calc_point_stats")
    average = fields.Float(
        string="Average",
        digits="Quality Tests",
        compute="_compute_standard_deviation_and_average",
    )
    standard_deviation = fields.Float(
        string="Standard Deviation",
        digits="Quality Tests",
        compute="_compute_standard_deviation_and_average",
    )
    supplier_count = fields.Integer(string="Suppliers", compute="_calc_point_stats")

    @api.depends("name", "title")
    def _compute_display_name(self):
        for pt in self:
            if pt.title:
                pt.display_name = f"{pt.name} - {pt.title}"
            else:
                pt.display_name = pt.name or ""

    @api.depends("spreadsheet_template_id")
    def _calc_ss_cell(self):
        for pt in self:
            if pt.spreadsheet_template_id and not pt.spreadsheet_check_cell:
                pt.spreadsheet_check_cell = pt.spreadsheet_template_id.check_cell or "A1"

    def _calc_point_stats(self):
        if not self.ids:
            for pt in self:
                pt.check_count = 0
                pt.supplier_count = 0
            return
        counts = self.env["quality.check"]._read_group(
            [("point_id", "in", self.ids)], ["point_id"], ["__count"]
        )
        count_map = {point.id: cnt for point, cnt in counts}
        suppliers = self.env["quality.check"]._read_group(
            [
                ("point_id", "in", self.ids),
                ("partner_id", "!=", False),
                ("quality_state", "in", ("pass", "fail")),
            ],
            ["point_id", "partner_id"],
            ["__count"],
        )
        sup_sets = {}
        for point, partner, _cnt in suppliers:
            sup_sets.setdefault(point.id, set()).add(partner.id)
        for pt in self:
            pt.check_count = count_map.get(pt.id, 0)
            pt.supplier_count = len(sup_sets.get(pt.id, set()))

    def _compute_standard_deviation_and_average(self):
        """Compute running mean and sample standard deviation (Welford, N - 1)."""
        for pt in self:
            if pt.test_type != "measure" or not pt.id:
                pt.average = 0.0
                pt.standard_deviation = 0.0
                continue
            evaluated = self.env["quality.check"].search(
                [("point_id", "=", pt.id), ("quality_state", "in", ("pass", "fail"))]
            )
            n = 0
            mean = 0.0
            m2 = 0.0
            for chk in evaluated:
                n += 1
                delta = chk.measure - mean
                mean += delta / n
                m2 += delta * (chk.measure - mean)
            pt.average = mean
            pt.standard_deviation = math.sqrt(m2 / (n - 1)) if n > 1 else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == _("New"):
                vals["name"] = seq.next_by_code("quality.point") or _("New")
        return super().create(vals_list)

    @api.model
    def _get_domain(self, product_ids, picking_type_id, measure_on=False):
        """Return search domain selecting active Control Points for given stock context."""
        products = self.env["product.product"].browse(product_ids)
        cat_ids = set()
        for prod in products:
            cat = prod.categ_id
            while cat:
                cat_ids.add(cat.id)
                cat = cat.parent_id
        dom = [
            ("active", "=", True),
            ("picking_type_ids", "in", [picking_type_id]),
            ("measure_frequency_type", "!=", "on_demand"),
        ]
        if measure_on:
            dom.append(("measure_on", "=", measure_on))
        product_filter = [
            "|",
            "&",
            ("apply_to", "=", "products"),
            "|",
            ("product_ids", "=", False),
            ("product_ids", "in", products.ids),
            "&",
            ("apply_to", "=", "categories"),
            "|",
            ("product_category_ids", "=", False),
            ("product_category_ids", "in", list(cat_ids)),
        ]
        return dom + product_filter

    def check_execute_now(self):
        self.ensure_one()
        freq = self.measure_frequency_type
        if freq == "all":
            return True
        if freq == "on_demand":
            return False
        if freq == "random":
            return random.uniform(0.0, 100.0) <= max(0.0, self.measure_frequency_value)
        if freq == "periodical":
            step = max(1, self.measure_frequency_unit_value or 1)
            now = fields.Datetime.now()
            if self.measure_frequency_unit == "week":
                since = now - timedelta(weeks=step)
            elif self.measure_frequency_unit == "month":
                since = now - relativedelta(months=step)
            else:
                since = now - timedelta(days=step)
            recent = self.env["quality.check"].search_count(
                [("point_id", "=", self.id), ("create_date", ">=", since)]
            )
            return recent == 0
        return False

    def _get_checks_values(self, products, company_id, existing_checks=None):
        """Build quality.check value dicts for matched control points."""
        vals_list = []
        existing = existing_checks or self.env["quality.check"]
        for pt in self:
            if not pt.check_execute_now():
                continue
            if pt.measure_on == "operation":
                if existing.filtered(lambda c, p=pt: c.point_id == p):
                    continue
                vals_list.append(pt._prepare_single_check_vals(company_id))
            else:
                for prod in products:
                    if not pt._matches_product(prod):
                        continue
                    if existing.filtered(
                        lambda c, p=pt, pr=prod: c.point_id == p and c.product_id == pr
                    ):
                        continue
                    vals_list.append(pt._prepare_single_check_vals(company_id, product=prod))
        return vals_list

    def _matches_product(self, product):
        self.ensure_one()
        if self.apply_to == "products":
            return not self.product_ids or product in self.product_ids
        if not self.product_category_ids:
            return True
        cat = product.categ_id
        while cat:
            if cat in self.product_category_ids:
                return True
            cat = cat.parent_id
        return False

    def _prepare_single_check_vals(self, company_id, product=False):
        self.ensure_one()
        return {
            "point_id": self.id,
            "title": self.title or self.name,
            "team_id": self.team_id.id,
            "company_id": company_id,
            "product_id": product.id if product else False,
            "test_type_id": self.test_type_id.id,
            "measure_on": self.measure_on,
            "note": self.note,
            "norm_unit": self.norm_unit,
            "spreadsheet_template_id": self.spreadsheet_template_id.id,
        }

    def _make_window_action(self, title, mode, domain, ctx=None):
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": "quality.check",
            "view_mode": mode,
            "domain": domain,
            "context": ctx or {},
        }

    def action_see_quality_checks(self):
        self.ensure_one()
        return self._make_window_action(
            _("Quality Checks — %s", self.display_name),
            "list,kanban,form,pivot,graph,calendar",
            [("point_id", "=", self.id)],
            {"default_point_id": self.id, "default_team_id": self.team_id.id},
        )

    def action_see_spc_control(self):
        self.ensure_one()
        return self._make_window_action(
            _("SPC Control Chart — %s", self.display_name),
            "graph,pivot,list,form",
            [("point_id", "=", self.id), ("quality_state", "in", ("pass", "fail"))],
            {"graph_mode": "line", "graph_measure": "measure"},
        )

    def action_see_supplier_quality_rate(self):
        self.ensure_one()
        return self._make_window_action(
            _("Supplier Quality Rate — %s", self.display_name),
            "pivot,graph,list",
            [
                ("point_id", "=", self.id),
                ("partner_id", "!=", False),
                ("quality_state", "in", ("pass", "fail")),
            ],
        )
