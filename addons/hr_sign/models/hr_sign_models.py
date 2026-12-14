# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import SUPERUSER_ID, Command, api, fields, models
from odoo.exceptions import AccessError, ValidationError

_EMP_ROLE_XMLID = "hr_sign.sign_item_role_employee_signatory"
_SIGN_USER_GROUP = "sign.group_sign_user"
_HR_MANAGER_GROUP = "hr.group_hr_manager"
_SHARED_ROLE_DOMAIN = "[('id', 'in', sign_template_responsible_ids)]"


def _build_sign_requests_window(env, sign_requests, title: str) -> dict:
    can_use_sign = env.user.has_group(_SIGN_USER_GROUP)
    if len(sign_requests) == 1 and can_use_sign:
        single_action = sign_requests.go_to_document()
        return single_action
    if can_use_sign:
        kanban_view = env.ref("sign.view_sign_request_kanban", raise_if_not_found=False)
        views = [
            (kanban_view.id if kanban_view else False, "kanban"),
            (False, "list"),
            (False, "form"),
        ]
        view_mode = "kanban,list,form"
    else:
        fallback = env.ref("hr_sign.sign_request_employee_view_kanban", raise_if_not_found=False)
        views = [(fallback.id if fallback else False, "kanban")]
        view_mode = "kanban"
    return {
        "type": "ir.actions.act_window",
        "name": title or env._("Signature Requests"),
        "res_model": "sign.request",
        "view_mode": view_mode,
        "views": views,
        "domain": [("id", "in", sign_requests.ids)],
        "context": {"create": False},
    }


def _deduplicated_employee_requests(employee):
    emp_su = employee.sudo()
    version_reqs = emp_su.version_ids.mapped("sign_request_ids")
    role_reqs = emp_su._get_employee_signatory_sign_items().mapped("sign_request_id")
    return emp_su.sign_request_ids | version_reqs | role_reqs


class CompleteEmployeeSign(models.Model):
    _inherit = "hr.employee"

    sign_request_ids = fields.Many2many(
        "sign.request", string="Signature Requests", groups="hr.group_hr_user", copy=False
    )
    sign_request_count = fields.Integer(
        "Signature Request Count",
        compute="_compute_sign_request_count",
        groups=_HR_MANAGER_GROUP,
    )

    def _get_employee_signatory_sign_items(self):
        emp_role = self.env.ref(_EMP_ROLE_XMLID, raise_if_not_found=False)
        if not emp_role or not self:
            return self.env["sign.request.item"].sudo()
        partner_ids = set()
        for emp in self.sudo():
            if emp.user_id.partner_id:
                partner_ids.add(emp.user_id.partner_id.id)
            if emp.work_contact_id:
                partner_ids.add(emp.work_contact_id.id)
        if not partner_ids:
            return self.env["sign.request.item"].sudo()
        return (
            self.env["sign.request.item"]
            .sudo()
            .search([("role_id", "=", emp_role.id), ("partner_id", "in", sorted(partner_ids))])
        )

    @api.depends("sign_request_ids", "version_ids.sign_request_ids")
    def _compute_sign_request_count(self) -> None:
        for emp in self:
            emp.sign_request_count = len(_deduplicated_employee_requests(emp))

    def open_employee_sign_requests(self) -> dict:
        self.ensure_one()
        emp_su = self.sudo()
        if (
            not self.env.su
            and not self.env.user.has_group(_HR_MANAGER_GROUP)
            and emp_su.user_id.id != self.env.uid
        ):
            raise AccessError(
                self.env._(
                    "You are not authorized to inspect another employee's signature requests."
                )
            )
        requests = _deduplicated_employee_requests(emp_su)
        return _build_sign_requests_window(self.env, requests, emp_su.name)

    def _open_sign_document_wizard(self) -> dict:
        if not self.env.su and not self.env.user.has_group(_HR_MANAGER_GROUP):
            raise AccessError(self.env._("Only HR Administrators can request employee signatures."))
        form_view = self.env.ref("hr_sign.view_hr_contract_sign", raise_if_not_found=False)
        ctx = dict(self.env.context, default_employee_ids=[Command.set(self.ids)])
        if len(self) == 1 and not ctx.get("default_version_id"):
            active_ver = self.sudo().current_version_id or self.sudo().version_id
            if active_ver:
                ctx["default_version_id"] = active_ver.id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Signature Request"),
            "res_model": "hr.contract.sign.document.wizard",
            "view_mode": "form",
            "views": [(form_view.id if form_view else False, "form")],
            "target": "new",
            "context": ctx,
        }


class CompleteEmployeePublicSign(models.Model):
    _inherit = "hr.employee.public"

    sign_request_ids = fields.Many2many(
        "sign.request",
        string="Signature Requests",
        compute="_compute_public_sign_requests",
        compute_sudo=True,
    )
    sign_request_count = fields.Integer(
        "Signature Request Count",
        compute="_compute_public_sign_request_count",
        compute_sudo=True,
    )

    def _public_sign_caller_privileges(self):
        # Both computes below run with compute_sudo=True, so self.env.su is
        # always True inside them and cannot reveal the real caller. Identify
        # the calling user via env.uid / env.user instead.
        uid = self.env.uid
        is_mgr = uid == SUPERUSER_ID or self.env.user.has_group(_HR_MANAGER_GROUP)
        return is_mgr, uid

    @api.depends_context("uid")
    def _compute_public_sign_requests(self):
        is_mgr, uid = self._public_sign_caller_privileges()
        empty_reqs = self.env["sign.request"]
        for pub in self:
            pub_su = pub.sudo()
            if is_mgr or (pub_su.user_id and pub_su.user_id.id == uid):
                pub.sign_request_ids = _deduplicated_employee_requests(pub_su.employee_id)
            else:
                pub.sign_request_ids = empty_reqs

    @api.depends_context("uid")
    def _compute_public_sign_request_count(self):
        is_mgr, uid = self._public_sign_caller_privileges()
        for pub in self:
            pub_su = pub.sudo()
            if is_mgr or (pub_su.user_id and pub_su.user_id.id == uid):
                pub.sign_request_count = len(_deduplicated_employee_requests(pub_su.employee_id))
            else:
                pub.sign_request_count = 0

    def open_employee_sign_requests(self) -> dict:
        self.ensure_one()
        if self.user_id and self.user_id.id == self.env.uid:
            return self.env.user.open_employee_sign_requests()
        if self.env.su or self.env.user.has_group(_HR_MANAGER_GROUP):
            return self.employee_id.open_employee_sign_requests()
        raise AccessError(
            self.env._("You can only view signature requests linked to your own profile.")
        )


class CompleteUsersHrSign(models.Model):
    _inherit = "res.users"

    def open_employee_sign_requests(self) -> dict:
        self.ensure_one()
        if (
            not self.env.su
            and self.id != self.env.uid
            and not self.env.user.has_group(_HR_MANAGER_GROUP)
        ):
            raise AccessError(self.env._("You can only view your own signature requests."))
        worker = self.sudo().employee_id[:1]
        requests = _deduplicated_employee_requests(worker) if worker else self.env["sign.request"]
        return _build_sign_requests_window(self.env, requests, worker.name if worker else self.name)


class CompleteVersionSign(models.Model):
    _inherit = "hr.version"

    sign_request_ids = fields.Many2many(
        "sign.request", string="Signature Requests", tracking=True, copy=False
    )
    sign_request_count = fields.Integer(
        "Signature Request Count", compute="_compute_sign_request_count"
    )

    @api.depends("sign_request_ids")
    def _compute_sign_request_count(self) -> None:
        for ver in self:
            ver.sign_request_count = len(ver.sign_request_ids.ids)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_sign_request_canceled(self) -> None:
        for version in self:
            active_reqs = version.sudo().sign_request_ids.filtered(lambda r: r.state != "canceled")
            if active_reqs:
                raise ValidationError(
                    self.env._(
                        "Cannot delete contract version '%(ver)s' while active or completed "
                        "signature requests are attached. Archive it instead.",
                        ver=version.display_name,
                    )
                )

    def open_sign_requests(self):
        self.ensure_one()
        return _build_sign_requests_window(self.env, self.sign_request_ids, self.display_name)


class MailActivityPlanTemplateHrSign(models.Model):
    _inherit = "mail.activity.plan.template"

    sign_activity_category = fields.Selection(
        related="activity_type_id.category",
        readonly=True,
    )
    sign_template_responsible_ids = fields.Many2many(
        "sign.item.role", string="Template Roles", compute="_compute_sign_template_responsible_ids"
    )
    responsible_count = fields.Integer(
        "Signer Role Count", compute="_compute_sign_template_responsible_ids"
    )
    employee_role_id = fields.Many2one(
        "sign.item.role",
        string="Employee Role",
        compute="_compute_employee_role_id",
        store=True,
        readonly=False,
        domain=_SHARED_ROLE_DOMAIN,
    )

    @api.depends("activity_type_id.category", "default_sign_template_id")
    def _compute_sign_template_responsible_ids(self):
        for step in self:
            tpl = step.default_sign_template_id
            if step.activity_type_id.category == "sign_request" and tpl:
                roles = tpl.sign_item_role_ids
                step.sign_template_responsible_ids = roles
                step.responsible_count = len(roles)
            else:
                step.sign_template_responsible_ids = self.env["sign.item.role"]
                step.responsible_count = 0

    @api.depends("sign_template_responsible_ids")
    def _compute_employee_role_id(self) -> None:
        default_emp_role = self.env.ref(_EMP_ROLE_XMLID, raise_if_not_found=False)
        for step in self:
            roles = step.sign_template_responsible_ids
            if not roles:
                step.employee_role_id = False
            elif step.employee_role_id and step.employee_role_id in roles:
                continue
            elif default_emp_role and default_emp_role in roles:
                step.employee_role_id = default_emp_role
            elif len(roles) == 1:
                step.employee_role_id = roles[:1]
            else:
                step.employee_role_id = False


class MailActivityScheduleHrSign(models.TransientModel):
    _inherit = "mail.activity.schedule"

    def _sign_exclude_activity_types(self) -> list[str]:
        return ["sign_request"] if self.res_model == "hr.employee" else []

    def _get_auto_sign_plan_templates(self):
        excluded = set(self._sign_exclude_activity_types())
        if not excluded or not self.plan_id:
            return self.env["mail.activity.plan.template"]
        return self.plan_id.template_ids.filtered(
            lambda st: (
                st.activity_type_id.category in excluded
                and st.default_sign_template_id
                and st.default_sign_template_id.responsible_count in (1, 2)
            )
        )

    def _plan_filter_activity_templates_to_schedule(self):
        templates = super()._plan_filter_activity_templates_to_schedule()
        auto_steps = self._get_auto_sign_plan_templates()
        return templates - auto_steps if auto_steps else templates

    def action_schedule_plan(self):
        auto_steps = self._get_auto_sign_plan_templates()
        outcome = super().action_schedule_plan()
        if not auto_steps:
            return outcome
        employees = self._get_applied_on_records()
        wizard_model = self.env["hr.contract.sign.document.wizard"]
        for employee in employees:
            active_ver = employee.sudo().current_version_id or employee.sudo().version_id
            for step in auto_steps:
                tpl = step.default_sign_template_id
                resolved = step._determine_responsible(
                    self.plan_on_demand_user_id,
                    self.activity_user_id_fname,
                    employee,
                    on_demand_role=self.plan_on_demand_role_id,
                )
                signer_owner = resolved.get("responsible") or self.env.user
                roles = tpl.sign_item_role_ids
                chosen_role = step.employee_role_id if step.employee_role_id in roles else roles[:1]
                wiz = wizard_model.create(
                    {
                        "employee_ids": [Command.set([employee.id])],
                        "version_id": active_ver.id if active_ver else False,
                        "sign_template_ids": [Command.set([tpl.id])],
                        "employee_role_id": chosen_role.id if chosen_role else False,
                        "responsible_id": signer_owner.id,
                        "subject": step.summary or self.env._("Signature Request - %s", tpl.name),
                        "message": step.note or "",
                        "mail_to": "work",
                    }
                )
                wiz.validate_signature()
        return outcome
