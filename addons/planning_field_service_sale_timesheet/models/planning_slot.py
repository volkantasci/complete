# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import _, api, fields, models
from odoo.addons.timer.utils.timer_utils import round_time_spent  # rounding helper
from odoo.fields import Domain
from odoo.tools import SQL, float_compare

MATERIAL_GROUP = "planning.group_field_service_allow_material"
QUOTATION_GROUP = "planning.group_field_service_allow_quotations"


class FieldServiceBillingSlot(models.Model):
    _inherit = "planning.slot"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        compute="_compute_sale_order_id",  # stored computed
        related=False,
        store=True,
        copy=False,
        index="btree_not_null",
    )
    partner_id = fields.Many2one(
        compute="_compute_partner_id",
        inverse="_inverse_partner_id",
        related=False,
        search=False,
        store=True,
        readonly=False,
    )
    under_warranty = fields.Boolean(string="Under Warranty", tracking=True)
    quotations_count = fields.Integer(
        string="Quotations", compute="_compute_quotations_count", compute_sudo=True
    )
    material_line_product_count = fields.Integer(
        string="Products", compute="_compute_material_line_product_count", compute_sudo=True
    )
    pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Pricelist",
        compute="_compute_pricelist_id",
        compute_sudo=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        compute="_compute_currency_id",
        compute_sql="_compute_sql_currency_id",
        compute_sudo=True,
    )
    intervention_timesheet_ids = fields.One2many(
        "account.analytic.line",
        "planning_slot_id",
        string="Timesheets",
        groups="hr_timesheet.group_hr_timesheet_user",
    )
    intervention_effective_hours = fields.Float(
        string="Recorded Hours",
        compute="_compute_intervention_effective_hours",
        compute_sudo=True,
    )
    allow_billable = fields.Boolean(
        string="Billable",
        compute="_compute_allow_billable",
        compute_sudo=True,
        search="_search_allow_billable",
    )
    allow_timesheets = fields.Boolean(
        string="Allow Timesheets",
        compute="_compute_allow_timesheets",
        compute_sudo=True,
        search="_search_allow_timesheets",
    )
    sale_warning_text = fields.Text(
        string="Sales Warning", compute="_compute_sale_warning_text", compute_sudo=True
    )

    # ------------------------------------------------------------------
    # Sale order / customer synchronization (R11)
    # ------------------------------------------------------------------
    @api.depends("sale_line_id", "sale_line_id.order_id", "partner_id")
    def _compute_sale_order_id(self):
        for slot in self:
            if slot.sale_line_id and slot.sale_line_id.order_id:
                slot.sale_order_id = slot.sale_line_id.order_id
            elif (
                slot.sale_order_id
                and slot.partner_id
                and slot.sale_order_id.partner_id.commercial_partner_id
                == slot.partner_id.commercial_partner_id
            ):
                slot.sale_order_id = slot.sale_order_id
            else:
                slot.sale_order_id = False

    @api.depends("sale_line_id.order_id.partner_id", "sale_order_id.partner_id")
    def _compute_partner_id(self):
        for slot in self:
            if slot.sale_line_id.order_id.partner_id:
                slot.partner_id = slot.sale_line_id.order_id.partner_id
            elif slot.sale_order_id.partner_id:
                slot.partner_id = slot.sale_order_id.partner_id  # sync customer
            else:
                slot.partner_id = slot.partner_id

    def _inverse_partner_id(self):
        for slot in self:
            if slot.sale_order_id and slot.partner_id:
                if (
                    slot.sale_order_id.partner_id.commercial_partner_id
                    != slot.partner_id.commercial_partner_id
                ):
                    slot.sale_order_id = False
            elif hasattr(super(), "_inverse_partner_id"):
                super(FieldServiceBillingSlot, slot)._inverse_partner_id()

    @api.onchange("sale_line_id")
    def _onchange_sale_line_id(self):
        if self.sale_line_id:
            self.sale_order_id = self.sale_line_id.order_id
            self.partner_id = self.sale_line_id.order_id.partner_id

    def _get_is_intervention_report_available_domain(self):  # union domains
        base = super()._get_is_intervention_report_available_domain()
        if base == [("id", "=", 0)]:
            return base
        domains = [
            [("under_warranty", "=", False)],
            [("sale_order_id", "!=", False)],
            [("intervention_timesheet_ids", "!=", False)],
        ]
        if hasattr(self, "_get_worksheet_report_available_domain"):
            domains.append(self._get_worksheet_report_available_domain())
        return Domain.OR([Domain(domain) for domain in domains] + [Domain(base)])

    def _is_intervention_report_available(self):  # report gating
        self.ensure_one()
        if not self._field_service_feature_enabled(
            "planning.group_field_service_allow_customer_report"
        ):
            return False
        if (
            ("worksheet_template_id" in self._fields and self.worksheet_template_id)
            or not self.under_warranty
            or self.sale_order_id
        ):
            return True
        return super()._is_intervention_report_available()

    def _get_fsm_sale_order(self):
        self.ensure_one()
        if self.sale_order_id:
            return self.sale_order_id
        if self.sale_line_id and self.sale_line_id.order_id:
            return self.sale_line_id.order_id
        return self.env["sale.order"].sudo().search(
            [
                "|",
                ("planning_slot_id", "=", self.id),
                ("order_line.planning_slot_id", "=", self.id),
            ],
            order="id asc",
            limit=1,
        )

    # ------------------------------------------------------------------
    # Compute helpers
    # ------------------------------------------------------------------
    @api.depends("partner_id", "sale_order_id")
    def _compute_pricelist_id(self):
        for slot in self:
            partner = slot.partner_id
            pricelist = (
                partner.property_product_pricelist
                if partner
                else self.env["product.pricelist"]
            )
            slot.pricelist_id = slot.sale_order_id.pricelist_id or pricelist

    @api.depends("pricelist_id", "company_id")
    def _compute_currency_id(self):
        for slot in self:
            slot.currency_id = (
                slot.pricelist_id.currency_id
                or slot.company_id.currency_id
                or self.env.company.currency_id
            )

    def _compute_sql_currency_id(self, table):  # sql counterpart
        return SQL(
            "COALESCE("
            "(SELECT pl.currency_id FROM sale_order so"
            " JOIN product_pricelist pl ON pl.id = so.pricelist_id"
            " WHERE so.id = %s),"
            "(SELECT c.currency_id FROM res_company c WHERE c.id = %s),"
            "%s::integer)",
            table.sale_order_id,
            table.company_id,
            self.env.company.id,
        )

    def _compute_quotations_count(self):  # linked quotations
        for slot in self:
            orders = (
                self.env["sale.order"]
                .sudo()
                .search(
                    [
                        ("id", "!=", slot.sale_order_id.id),
                        "|",
                        ("planning_slot_id", "=", slot.id),
                        ("order_line.planning_slot_id", "=", slot.id),
                    ]
                )
            )
            slot.quotations_count = len(orders)

    def _compute_material_line_product_count(self):  # catalog products
        for slot in self:
            slot.material_line_product_count = len(slot._get_fsm_material_lines())

    @api.depends("intervention_timesheet_ids.unit_amount")
    def _compute_intervention_effective_hours(self):  # recorded hours
        for slot in self:
            slot.intervention_effective_hours = sum(  # total time
                slot.intervention_timesheet_ids.mapped("unit_amount")
            )

    def _compute_allow_billable(self):  # billable flag
        if hasattr(super(), "_compute_allow_billable"):
            super()._compute_allow_billable()
        else:
            for slot in self:
                slot.allow_billable = False
        for slot in self:
            if not slot.allow_billable:
                slot.allow_billable = bool(slot.partner_id)

    def _search_allow_billable(self, operator, value):  # billable search
        values = list(value) if isinstance(value, (list, tuple, set)) else [value]
        has_true = any(bool(v) and str(v).lower() not in ("false", "0") for v in values)
        want = has_true if operator in ("=", "in") else not has_true
        fsm_dom = Domain("partner_id", "!=" if want else "=", False)
        if hasattr(super(), "_search_allow_billable"):
            base_dom = Domain(super()._search_allow_billable(operator, value))
            return list(Domain.OR([base_dom, fsm_dom]) if want else Domain.AND([base_dom, fsm_dom]))
        return list(fsm_dom)

    def _compute_allow_timesheets(self):
        if hasattr(super(), "_compute_allow_timesheets"):
            super()._compute_allow_timesheets()
        else:
            for slot in self:
                slot.allow_timesheets = False
        project = self.env.company.planning_project_id
        for slot in self:
            if slot.allow_timesheets:
                continue
            slot.allow_timesheets = bool(
                slot.partner_id
                and (slot.company_id.planning_project_id or project)
                and (slot.company_id.planning_project_id or project).allow_timesheets
            )

    def _search_allow_timesheets(self, operator, value):
        values = list(value) if isinstance(value, (list, tuple, set)) else [value]
        has_true = any(bool(v) and str(v).lower() not in ("false", "0") for v in values)
        want = has_true if operator in ("=", "in") else not has_true
        fsm_dom = Domain("partner_id", "!=" if want else "=", False)
        if hasattr(super(), "_search_allow_timesheets"):
            base_dom = Domain(super()._search_allow_timesheets(operator, value))
            return list(Domain.OR([base_dom, fsm_dom]) if want else Domain.AND([base_dom, fsm_dom]))
        return list(fsm_dom)

    def _compute_sale_warning_text(self):
        for slot in self:
            warnings = []
            product = slot.sale_line_id.product_id if slot.sale_line_id else False
            if product and product.sale_line_warn == "warning":
                warnings.append(product.sale_line_warn_msg or "")
            slot.sale_warning_text = "\n".join(filter(None, warnings))

    # ------------------------------------------------------------------
    # Product catalog helpers
    # ------------------------------------------------------------------
    def _get_fsm_material_lines(self, product_ids=None):
        self.ensure_one()
        domain = [
            ("planning_slot_id", "=", self.id),
            ("display_type", "=", False),
        ]
        if product_ids:
            domain.append(("product_id", "in", list(product_ids)))
        return self.env["sale.order.line"].sudo().search(domain)

    def _get_material_sale_lines(self, order=None):  # material sale lines
        self.ensure_one()
        excluded = self.sudo().employee_ids.sudo().timesheet_product_id
        time_product = self.env.ref("sale_timesheet.time_product", raise_if_not_found=False)
        if time_product:
            excluded |= time_product
        travel = self.company_id.travel_time_invoicing_product_id
        if travel:
            excluded |= travel.product_variant_id
        domain = [
            ("display_type", "=", False),
            ("product_uom_qty", ">", 0),
            "|",
            ("planning_slot_id", "=", self.id),
            ("order_id.planning_slot_id", "=", self.id),
        ]
        if order:
            domain.append(("order_id", "=", order.id))
        lines = self.env["sale.order.line"].sudo().search(domain)
        return lines.filtered(lambda line: line.product_id not in excluded)

    def _get_fsm_catalog_quantity(self, product):  # catalog quantity
        self.ensure_one()
        lines = self._get_fsm_material_lines([product.id])
        quantity = sum(lines.mapped("product_uom_qty"))
        timesheet_products = self._get_fsm_timesheet_products()
        if product in timesheet_products:
            timesheets = (
                self.env["account.analytic.line"]
                .sudo()
                .search(
                    [
                        ("planning_slot_id", "=", self.id),
                        ("product_id", "=", product.id),
                    ]
                )
            )
            quantity += sum(timesheets.mapped("unit_amount"))
        return quantity

    def _get_fsm_timesheet_products(self):  # service products of the employees
        self.ensure_one()
        return self.sudo().employee_ids.sudo().mapped("timesheet_product_id")

    def _get_fsm_catalog_lines(self, product_ids=None):
        self.ensure_one()
        return self._get_fsm_material_lines(product_ids)

    def _get_available_product_materials_domain(self):  # catalog domain
        domain = [
            ("sale_ok", "=", True),
            ("type", "in", ["consu", "product", "service"]),
            ("company_id", "in", [False] + self.env.companies.ids),
        ]
        timesheet_products = self._get_fsm_timesheet_products()
        if timesheet_products:
            domain = Domain.OR(
                [Domain(domain), Domain("id", "in", timesheet_products.ids)]
            )
        return domain

    def _update_fsm_catalog_quantity(self, product, quantity, line=None):  # update order line
        self.ensure_one()
        quantity = max(0.0, float(quantity or 0.0))
        lines = (
            line
            if line
            else self._get_fsm_material_lines([product.id]).filtered(
                lambda candidate: candidate.product_id == product
            )
        )
        order = self._get_fsm_sale_order()
        if not order:
            if quantity <= 0:
                return {"quantity": 0.0, "subtotal": 0.0}
            order = self._ensure_fsm_sale_order()
            lines = self.env["sale.order.line"]
        line = lines[:1]
        if line and quantity <= 0:
            if order.state in ("draft", "sent"):
                line.unlink()
            else:
                line.write({"product_uom_qty": 0.0})
            return {"quantity": 0.0, "subtotal": 0.0}
        if line:
            line.write({"product_uom_qty": quantity})
        elif quantity > 0:
            line = self.env["sale.order.line"].sudo().create(
                {
                    "order_id": order.id,
                    "product_id": product.id,
                    "product_uom_qty": quantity,
                    "planning_slot_id": self.id,
                }
            )
            line._compute_name()
        if line and line._should_reset_under_warranty():
            line.price_unit = 0.0
        subtotal = sum(line.price_subtotal for line in self._get_fsm_material_lines([product.id]))
        line_qty = sum(line.product_uom_qty for line in self._get_fsm_material_lines([product.id]))
        return {"quantity": line_qty, "subtotal": subtotal, "line_id": line.id if line else False}

    def action_view_material(self):  # open product catalog
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "planning_field_service_sale_timesheet.field_service_product_kanban_action"
        )
        action.update(
            {
                "name": _("Add Products"),
                "domain": self._get_available_product_materials_domain(),
                "context": {
                    **self.env.context,
                    "intervention_id": self.id,
                    "product_catalog_order_id": self.id,
                    "product_catalog_order_model": "planning.slot",
                    "product_catalog_currency_id": self.currency_id.id,
                    "child_field": "material_line_ids",
                    "show_prices": True,
                    "order_id": self.id,
                    "order_customer_id": self.partner_id.id,
                },
            }
        )
        return action

    def action_new_quotation(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("New Quotation"),
            "res_model": "sale.order",
            "view_mode": "form",
            "context": {
                "default_partner_id": self.partner_id.id,
                "default_planning_slot_id": self.id,
                "default_company_id": self.company_id.id,  # current company
                "default_origin": self.display_name,
            },
        }

    def action_view_quotations(self):  # open quotations
        self.ensure_one()
        orders = (
            self.env["sale.order"]
            .sudo()
            .search(
                [
                    "|",
                    ("planning_slot_id", "=", self.id),
                    ("order_line.planning_slot_id", "=", self.id),
                ]
            )
        )
        action = {
            "type": "ir.actions.act_window",
            "name": _("Quotations"),
            "res_model": "sale.order",
            "view_mode": "list,form",
            "domain": [("id", "in", orders.ids)],
        }
        if len(orders) == 1:
            action.update({"view_mode": "form", "res_id": orders.id})
        return action

    def action_open_timesheets(self):
        self.ensure_one()
        # A project/task-linked planning shift keeps the project-timesheet
        # action from project_timesheet_forecast; the intervention-specific
        # action applies to shifts without a project/task link (R26).
        if self.project_id or self.task_id:
            return super().action_open_timesheets()
        employee = self.employee_public_ids[:1]
        project = self.company_id.planning_project_id or self.env.company.planning_project_id
        action = self.env["ir.actions.actions"]._for_xml_id("hr_timesheet.timesheet_action_all")
        action.update(
            {
                "domain": [("planning_slot_id", "=", self.id)],
                "context": {
                    "default_planning_slot_id": self.id,
                    "default_project_id": project.id if project else False,
                    "default_employee_id": employee.id if employee else False,
                    "grid_anchor": fields.Date.to_string(self.start_datetime.date())
                    if self.start_datetime
                    else False,
                    "is_timesheet": 1,
                },
            }
        )
        return action

    # ------------------------------------------------------------------
    # Sales order & billing generation on completion
    # ------------------------------------------------------------------
    def _ensure_fsm_sale_order(self):
        self.ensure_one()
        order = self._get_fsm_sale_order()
        if order:
            if order.state in ("draft", "sent"):
                order.with_context(generate_planning_slot=False).action_confirm()
            return order
        if not self.partner_id:
            return self.env["sale.order"]
        service_product = self.role_id.product_ids.filtered("planning_enabled")[:1]
        product = service_product.product_variant_id if service_product else False
        # Creating the billing document on completion is a server-side step of
        # the intervention; the caller's rights on shifts are checked before
        # this method is reached.
        order = self.env["sale.order"].sudo().create(
            {
                "partner_id": self.partner_id.id,
                "company_id": self.company_id.id,
                "planning_slot_id": self.id,
                "origin": _("Field Service Intervention #%s", self.id),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": max(self.allocated_hours or 1.0, 1.0),
                            "planning_slot_id": self.id,
                        },
                    )
                ]
                if product
                else [],
            }
        )
        order.with_context(generate_planning_slot=False).action_confirm()
        self.sale_order_id = order.id
        if not self.sale_line_id and order.order_line:
            self.sale_line_id = order.order_line[0].id
        return order

    def _get_timesheet_min_duration_rounding(self):
        icp = self.env["ir.config_parameter"].sudo()  # config params
        min_dur = icp.get_int("timesheet_grid.timesheet_min_duration", 15)
        rounding = icp.get_int("timesheet_grid.timesheet_rounding", 15)
        return min_dur, rounding

    def _generate_timesheets(self):  # create timesheets
        self.ensure_one()
        company = self.company_id
        project = company.planning_project_id  # configured project
        if not project or not project.allow_timesheets:
            return self.env["account.analytic.line"]
        if not (self.start_datetime and self.end_datetime):  # missing bounds
            return self.env["account.analytic.line"]
        hours = (self.end_datetime - self.start_datetime).total_seconds() / 3600.0
        if hours <= 0:
            return self.env["account.analytic.line"]
        min_dur, rounding = self._get_timesheet_min_duration_rounding()
        rounded_hours = round_time_spent(hours * 60.0, min_dur, rounding) / 60.0
        employees = self.employee_ids or self.resource_ids.mapped("employee_id")
        if not employees:
            return self.env["account.analytic.line"]
        Line = self.env["account.analytic.line"]
        created = Line
        for employee in employees:
            product = employee.sudo().timesheet_product_id or (
                self.sale_line_id.product_id if self.sale_line_id else False
            )
            vals = {
                "name": self.display_name or _("Field Service"),
                "project_id": project.id,
                "employee_id": employee.id,
                "unit_amount": round(rounded_hours, 4),
                "date": self.end_datetime.date(),
                "company_id": company.id,
                "planning_slot_id": self.id,
                "partner_id": self.partner_id.id if self.partner_id else False,
            }
            if product:
                vals["product_id"] = product.id
            if self.sale_line_id:
                vals["so_line"] = self.sale_line_id.id
            created |= Line.sudo().create(vals)
        self.intervention_effective_hours = sum(created.mapped("unit_amount"))
        return created

    def _generate_service_sale_order_lines(self, timesheets):  # sync service line
        self.ensure_one()
        order = self._get_fsm_sale_order()
        if not order or not order.order_line:
            return self.env["sale.order.line"]
        service_line = order.order_line.filtered(lambda line: not line.display_type)[:1]
        if not service_line:
            return self.env["sale.order.line"]
        if service_line.planning_slot_id != self:
            service_line.planning_slot_id = self
        if self.under_warranty and service_line._should_reset_under_warranty():
            service_line.price_unit = 0.0
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        remaining = service_line.product_uom_qty - service_line.qty_delivered
        if float_compare(remaining, 0.0, precision_digits=precision) > 0:
            service_line.qty_delivered = service_line.qty_delivered + remaining
        return service_line

    def _get_travel_fee_quantity(self):  # travel fee qty
        self.ensure_one()
        company = self.company_id
        if not company.field_service_travel_fees:
            return 0.0
        if company.field_service_travel_fees_mode == "fixed":
            return 1.0
        partner = self.partner_id
        resource = (
            self.resource_ids.filtered(lambda r: r.resource_type == "user")[:1]
            or self.resource_ids[:1]
        )
        work_location = (
            resource._get_work_location(company) if resource else self.env["res.partner"]
        )
        distance = 0.0
        if (
            partner
            and work_location
            and hasattr(partner, "_get_travel_information_between_partners")
        ):
            info = partner._get_travel_information_between_partners(work_location)
            if info and info.get("travel_distance"):
                distance = info["travel_distance"] * 2.0
        if not distance:
            self.message_post(
                body=_(
                    "Travel distance fees were skipped because the work location or "
                    "customer address has no valid coordinates."
                )
            )
            return 0.0
        return float(math.ceil(distance))

    def _generate_travel_sol(self):  # travel order line
        self.ensure_one()
        company = self.company_id
        product = company.travel_time_invoicing_product_id
        quantity = self._get_travel_fee_quantity()
        if not product or quantity <= 0:
            return self.env["sale.order.line"]
        order = self._ensure_fsm_sale_order()
        if not order:
            return self.env["sale.order.line"]
        variant = product.product_variant_id
        vals = {
            "order_id": order.id,
            "product_id": variant.id,
            "product_uom_qty": quantity,
            "planning_slot_id": self.id,
        }
        if self.under_warranty:
            vals["price_unit"] = 0.0
        return self.env["sale.order.line"].sudo().create(vals)

    def _can_auto_deliver_material(self, line):  # shared auto-deliver hook
        return line.product_id.service_policy != "delivered_milestones"

    def _prepare_materials_delivery(self, timesheets):  # material delivery
        self.ensure_one()
        order = self._get_fsm_sale_order()
        if not order:
            return True
        lines = self._get_fsm_material_lines()
        for line in lines:
            if self.under_warranty and line._should_reset_under_warranty():
                line.price_unit = 0.0
            if self._can_auto_deliver_material(line):
                line.qty_delivered = line.product_uom_qty
        return True

    def _action_complete(self, from_status_bar=False):  # completion billing
        res = super()._action_complete(from_status_bar=from_status_bar)
        self.ensure_one()
        order = self._ensure_fsm_sale_order()
        if not order:
            return res
        timesheets = self._generate_timesheets()
        self._generate_service_sale_order_lines(timesheets)
        self._generate_travel_sol()
        self._prepare_materials_delivery(timesheets)
        return res

    # ------------------------------------------------------------------
    # Report data
    # ------------------------------------------------------------------
    def _get_report_billing_rows(self):
        self.ensure_one()
        order = self._get_fsm_sale_order()
        if not order:
            return [], 0.0
        rows = []
        total = 0.0
        for line in self._get_fsm_material_lines():
            rows.append(
                {
                    "product": line.product_id.display_name,
                    "quantity": line.product_uom_qty,
                    "price_unit": line.price_unit,
                    "taxes": ", ".join(line.tax_ids.mapped("tax_label")),
                    "subtotal": line.price_subtotal,
                }
            )
            total += line.price_subtotal
        return rows, total

    def _get_report_timesheet_rows(self):
        self.ensure_one()
        return [
            {
                "date": line.date,
                "employee": line.employee_id.name or "",
                "name": line.name or "",
                "hours": line.unit_amount,
            }
            for line in self.intervention_timesheet_ids
        ]
