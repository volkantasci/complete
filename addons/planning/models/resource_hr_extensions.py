# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import uuid
from datetime import datetime, time, timedelta
from urllib.parse import urlencode

from odoo import _, api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError
from odoo.tools.sql import column_exists, create_column


class CompletePlanningResource(models.Model):
    _inherit = "resource.resource"

    role_ids = fields.Many2many(
        comodel_name="planning.role",
        relation="resource_resource_planning_role_rel",
        column1="resource_resource_id",
        column2="planning_role_id",
        string="Roles",
        compute="_eval_resource_roles",
        store=True,
        readonly=False,
    )
    default_role_id = fields.Many2one(
        comodel_name="planning.role",
        string="Default Role",
        groups="hr.group_hr_user",
        compute="_eval_primary_role",
        store=True,
        readonly=False,
        ondelete="set null",
    )
    assigned_employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Assigned To",
        ondelete="set null",
        domain="[('company_id', 'in', [company_id, False])]",
    )
    job_id = fields.Many2one(
        comodel_name="hr.job",
        related="employee_id.job_id",
        string="Job Position",
        store=True,
        readonly=True,
    )

    @api.depends("default_role_id")
    def _eval_resource_roles(self):
        for res in self:
            if res.default_role_id and res.default_role_id not in res.role_ids:
                res.role_ids |= res.default_role_id

    @api.depends("role_ids")
    def _eval_primary_role(self):
        for res in self:
            if res.default_role_id and res.default_role_id not in res.role_ids:
                res.default_role_id = res.role_ids[:1]
            elif not res.default_role_id and res.role_ids:
                res.default_role_id = res.role_ids[:1]

    @api.depends("name", "resource_type", "default_role_id.name", "job_title")
    @api.depends_context("show_job_title")
    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get("show_job_title"):
            return
        for res in self:
            if res.resource_type == "material" and res.default_role_id:
                res.display_name = f"{res.name} ({res.default_role_id.name})"
            elif res.resource_type == "user" and res.job_title:
                res.display_name = f"{res.name} ({res.job_title})"

    def _store_avatar_card_fields(self, res: Store.FieldList):
        super()._store_avatar_card_fields(res)
        res.extend(["color"])
        res.many("role_ids", ["name", "color"], predicate=lambda _rec: True)
        res.one("default_role_id", ["name", "color"], predicate=lambda _rec: True)

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        if self.env.context.get("from_planning"):
            for res in created.filtered(
                lambda r: r.resource_type == "user" and not r.employee_id
            ):
                self.env["hr.employee"].sudo().create(
                    {
                        "name": res.name,
                        "resource_id": res.id,
                        "company_id": res.company_id.id,
                    }
                )
        return created

    def get_materials_assigned_to_human_resources(self) -> list[int]:
        """Return material resource IDs whose ``assigned_employee_id`` matches ``self``."""
        human_emps = self.sudo().filtered(lambda r: r.resource_type == "user").mapped("employee_id")
        if not human_emps:
            return []
        mats = (
            self.env["resource.resource"]
            .sudo()
            .search(
                [
                    ("resource_type", "=", "material"),
                    ("assigned_employee_id", "in", human_emps.ids),
                    ("active", "=", True),
                ]
            )
        )
        return mats.ids

    def _manage_archived_resources(self, cutoff_date=None):
        """Unassign ``self`` from shifts starting after cutoff and split straddling shifts (R8)."""
        if not self:
            return
        base_day = cutoff_date or fields.Date.today()
        cutoff_dt = datetime.combine(base_day + timedelta(days=1), time.min)
        Slot = self.env["planning.slot"].sudo().with_context(active_test=False)
        future_slots = Slot.search(
            [
                ("resource_ids", "in", self.ids),
                ("end_datetime", ">", cutoff_dt),
            ]
        )
        res_id_set = set(self.ids)
        for slot in future_slots:
            remaining_res = [rid for rid in slot.resource_ids.ids if rid not in res_id_set]
            if slot.start_datetime and slot.start_datetime < cutoff_dt:
                slot.with_context(planning_skip_recurrency=True).copy(
                    {
                        "start_datetime": cutoff_dt,
                        "end_datetime": slot.end_datetime,
                        "resource_ids": [(6, 0, remaining_res)],
                        "state": slot.state,
                    }
                )
                slot.with_context(planning_skip_recurrency=True).write({"end_datetime": cutoff_dt})
            else:
                slot.with_context(planning_skip_recurrency=True).write(
                    {"resource_ids": [(6, 0, remaining_res)]}
                )

    def action_archive(self) -> bool:
        self._manage_archived_resources(cutoff_date=fields.Date.today())
        return super().action_archive()

    def action_open_material_form(self) -> dict:
        self.ensure_one()
        view = self.env.ref("planning.complete_planning_material_form", raise_if_not_found=False)
        return {
            "type": "ir.actions.act_window",
            "res_model": "resource.resource",
            "res_id": self.id,
            "view_mode": "form",
            "views": [[view.id if view else False, "form"]],
            "target": "current",
        }


class CompletePlanningEmployee(models.Model):
    _inherit = "hr.employee"

    _employee_token_unique = models.Constraint(
        "UNIQUE(employee_token)",
        "Employee planning security token must be unique.",
    )

    default_planning_role_id = fields.Many2one(
        comodel_name="planning.role",
        related="resource_id.default_role_id",
        string="Default Planning Role",
        readonly=False,
        groups="hr.group_hr_user",
    )
    planning_role_ids = fields.Many2many(
        comodel_name="planning.role",
        related="resource_id.role_ids",
        string="Planning Roles",
        readonly=False,
        groups="hr.group_hr_user",
    )
    employee_token = fields.Char(
        string="Planning Security Token",
        default=lambda _rec: str(uuid.uuid4()),
        copy=False,
        groups="hr.group_hr_user",
    )
    has_slots = fields.Boolean(string="Has Planning Shifts", compute="_eval_has_slots")

    def _auto_init(self):
        if not column_exists(self.env.cr, "hr_employee", "employee_token"):
            create_column(self.env.cr, "hr_employee", "employee_token", "varchar")
            self.env.cr.execute("SELECT id FROM hr_employee WHERE employee_token IS NULL")
            for (emp_id,) in self.env.cr.fetchall():
                self.env.cr.execute(
                    "UPDATE hr_employee SET employee_token = %s WHERE id = %s",
                    (str(uuid.uuid4()), emp_id),
                )
        return super()._auto_init()

    def _eval_has_slots(self):
        Slot = self.env["planning.slot"].sudo()
        for emp in self:
            emp.has_slots = bool(
                emp.resource_id
                and Slot.search_count([("resource_ids", "in", emp.resource_id.ids)], limit=1)
            )

    def _ensure_employee_token(self):
        for emp in self.sudo():
            if not emp.employee_token:
                emp.employee_token = str(uuid.uuid4())

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("employee_token"):
                vals["employee_token"] = str(uuid.uuid4())
        return super().create(vals_list)

    def _planning_get_url(self, date_start=None, date_end=None):
        """Build authenticated backend URL into My Planning Gantt focused on the range."""
        self.ensure_one()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        action = self.env.ref("planning.planning_action_open_shift", raise_if_not_found=False)
        path = f"/odoo/action-{action.id}" if action else "/odoo/my-planning"
        params = {}
        if date_start:
            params["date_start"] = str(date_start)
        if date_end:
            params["date_end"] = str(date_end)
        query = f"?{urlencode(params)}" if params else ""
        return f"{base_url}{path}{query}"

    def action_view_planning(self) -> dict:
        self.ensure_one()
        act = self.env["ir.actions.actions"]._for_xml_id(
            "planning.planning_action_schedule_by_resource"
        )
        act["domain"] = [("resource_ids", "in", self.resource_id.ids)]
        act["context"] = {
            "default_resource_ids": self.resource_id.ids,
            "search_default_group_by_resource": 1,
        }
        return act


class CompletePlanningEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    has_slots = fields.Boolean(string="Has Planning Shifts", compute="_eval_public_has_slots")

    def _eval_public_has_slots(self):
        Slot = self.env["planning.slot"].sudo()
        for emp in self:
            emp.has_slots = bool(
                emp.resource_id
                and Slot.search_count([("resource_ids", "in", emp.resource_id.ids)], limit=1)
            )

    def action_view_planning(self) -> dict:
        self.ensure_one()
        act = self.env["ir.actions.actions"]._for_xml_id(
            "planning.planning_action_schedule_by_resource"
        )
        act["domain"] = [("resource_ids", "in", self.resource_id.ids)]
        act["context"] = {"search_default_group_by_resource": 1}
        return act


class CompletePlanningDeparture(models.Model):
    _inherit = "hr.employee.departure"

    def action_register(self) -> bool:
        res = super().action_register()
        for dep in self:
            emp = dep.employee_id
            if emp and emp.resource_id:
                emp.resource_id.sudo()._manage_archived_resources(
                    cutoff_date=dep.departure_date or fields.Date.today()
                )
        return res


class CompletePlanningCompany(models.Model):
    _inherit = "res.company"

    _planning_self_unassign_days_before_positive = models.Constraint(
        "CHECK(planning_self_unassign_days_before >= 0)",
        "Self-unassignment lead time cannot be negative.",
    )

    planning_generation_interval = fields.Integer(
        string="Recurring Horizon", default=6, required=True
    )
    planning_employee_unavailabilities = fields.Selection(
        string="Shift Changes",
        selection=[
            ("switch", "Request a replacement"),
            ("unassign", "Remove themselves from shifts"),
        ],
        default="switch",
        required=True,
    )
    planning_self_unassign_days_before = fields.Integer(string="Days Before Shift Start", default=0)
    field_service_travel_fees = fields.Boolean(string="Travel Fees", default=False)


class CompletePlanningSettings(models.TransientModel):
    _inherit = "res.config.settings"

    planning_generation_interval = fields.Integer(
        string="Recurring Horizon",
        related="company_id.planning_generation_interval",
        readonly=False,
    )
    planning_employee_unavailabilities = fields.Selection(
        string="Shift Changes",
        related="company_id.planning_employee_unavailabilities",
        readonly=False,
    )
    planning_self_unassign_days_before = fields.Integer(
        string="Days Before Shift Start",
        related="company_id.planning_self_unassign_days_before",
        readonly=False,
    )
    field_service_travel_fees = fields.Boolean(
        string="Travel Fees",
        related="company_id.field_service_travel_fees",
        readonly=False,
    )
    group_field_service_allow_geolocation = fields.Boolean(
        string="Geolocation",
        implied_group="planning.group_field_service_allow_geolocation",
    )
    group_field_service_allow_customer_report = fields.Boolean(
        string="Customer Report",
        implied_group="planning.group_field_service_allow_customer_report",
    )
    group_field_service_allow_material = fields.Boolean(
        string="Products",
        implied_group="planning.group_field_service_allow_material",
    )
    group_field_service_hide_price = fields.Boolean(
        string="Hide prices on customer report",
        implied_group="planning.group_field_service_hide_price",
    )
    group_field_service_allow_quotations = fields.Boolean(
        string="Quotations",
        implied_group="planning.group_field_service_allow_quotations",
    )
    group_field_service_allow_customer_ratings = fields.Boolean(
        string="Customer Ratings",
        implied_group="planning.group_field_service_allow_customer_ratings",
    )
    group_field_service_allow_equipment = fields.Boolean(
        string="Equipment",
        implied_group="planning.group_field_service_allow_equipment",
    )
    module_planning_field_service = fields.Boolean(
        string="Field Service",
    )
    module_planning_field_service_worksheet = fields.Boolean(
        string="Field Service Reports"
    )
    module_planning_field_service_sale_timesheet = fields.Boolean(
        string="Field Service Billing"
    )


class CompletePlanningReportGuard(models.Model):
    _inherit = "ir.actions.report"

    def create_action(self) -> bool:
        for rec in self:
            if rec.report_name == "planning.slot_report":
                raise UserError(
                    _(
                        "The Planning schedule PDF cannot be attached to the generic Print menu. "
                        "Use the Print button inside Planning Gantt or Calendar views instead."
                    )
                )
        return super().create_action()

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None) -> tuple:
        report = self._get_report(report_ref)
        if report.report_name == "planning.slot_report" and not (
            self.env.context.get("allow_printing_planning_report")
            or (data and data.get("weeks"))
        ):
            raise UserError(
                _(
                    "Print schedules using the Print action from the Planning Gantt or Calendar "
                    "toolbar so the selected date range and grid layout are prepared."
                )
            )
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)


class CompletePlanningMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        hidden = super()._load_menus_blacklist()
        if self.env.user.has_group("planning.group_planning_manager"):
            all_menu = self.env.ref("planning.planning_menu_all_planning", raise_if_not_found=False)
            if all_menu:
                hidden.append(all_menu.id)
        return hidden


class CompletePlanningGroups(models.Model):
    _inherit = "res.groups"

    @api.model
    def _get_light_group_xmlids(self):
        groups = super()._get_light_group_xmlids()
        if isinstance(groups, set):
            return groups | {"planning.group_planning_user"}
        if isinstance(groups, list):
            if "planning.group_planning_user" not in groups:
                return [*groups, "planning.group_planning_user"]
            return groups
        return groups
