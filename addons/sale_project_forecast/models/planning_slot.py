# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class SaleProjectForecastPlanningSlot(models.Model):
    _inherit = "planning.slot"

    sale_line_id = fields.Many2one(
        compute="_compute_sale_line_id",
        store=True,
        readonly=False,
    )
    allow_billable = fields.Boolean(
        string="Billable",
        compute="_compute_allow_billable",
        search="_search_allow_billable",
        help="Whether the shift's project is billable; mirrors the project "
        "billability setting.",
    )

    # ------------------------------------------------------------------
    # Sales order item <-> project/task synchronisation (R15)
    # ------------------------------------------------------------------
    @api.depends(
        "task_id",
        "task_id.sale_line_id",
        "project_id",
        "project_id.sale_line_id",
    )
    def _compute_sale_line_id(self):
        """Default the order item from the task or the project (R15).

        A shift without an order item yet adopts the one carried by its
        task or, failing that, by its project.
        """
        for slot in self:
            if slot.sale_line_id:
                continue
            line = slot.task_id.sale_line_id or slot.project_id.sale_line_id
            if line:
                slot.sale_line_id = line

    @api.onchange("project_id", "task_id")
    def _onchange_project_and_task(self) -> None:
        """Default the order item from the task or the project (R15).

        Form-level mirror of ``_compute_sale_line_id``: choosing a project
        or a task on a shift with no sales order item yet defaults the
        order item from the task's or the project's own item.
        """
        for slot in self:
            if slot.sale_line_id:
                continue
            line = slot.task_id.sale_line_id or slot.project_id.sale_line_id
            if line:
                slot.sale_line_id = line

    @api.depends(
        "task_id",
        "template_id",
        "template_id.project_id",
        "sale_line_id",
        "sale_line_id.task_id",
        "sale_line_id.project_id",
        "sale_line_id.order_id",
    )
    def _compute_project_id(self):
        """Fill the project from the sale line first, then task/template.

        The sale line's generated task project, its own generated project,
        or the parent order's project feed an empty project field before
        the task, shift template and context default rules of Project
        Planning apply (R8/R15).
        """
        for slot in self:
            if slot.project_id or not slot.sale_line_id:
                continue
            line = slot.sale_line_id
            slot.project_id = (
                line.task_id.project_id or line.project_id or line.order_id.project_id
            )
        super()._compute_project_id()

    @api.depends(
        "project_id",
        "template_id",
        "template_id.task_id",
        "sale_line_id",
        "sale_line_id.task_id",
    )
    def _compute_task_id(self):
        """Fill the task from the sale line, then from the template.

        The sale line's generated task feeds an empty task field, keeping
        the project/task pair consistent before the shift template rules
        of Project Planning apply (R8/R15).
        """
        for slot in self:
            if slot.task_id or not slot.sale_line_id:
                continue
            task = slot.sale_line_id.task_id
            if task and (not slot.project_id or task.project_id == slot.project_id):
                slot.task_id = task
        super()._compute_task_id()

    # ------------------------------------------------------------------
    # Billability mirror of the linked project
    # ------------------------------------------------------------------
    @api.depends("project_id", "project_id.allow_billable")
    def _compute_allow_billable(self) -> None:
        for slot in self:
            slot.allow_billable = bool(slot.project_id.allow_billable)

    def _search_allow_billable(self, operator, value) -> list:
        """Search translation mirroring ``_compute_allow_billable``.

        A shift counts as billable when its project is billable; shifts
        without a project are never billable.
        """
        values = list(value) if isinstance(value, (list, tuple, set)) else [value]
        if operator in ("=", "in"):
            if any(values):
                return [("project_id.allow_billable", "=", True)]
            return [
                "|",
                ("project_id", "=", False),
                ("project_id.allow_billable", "!=", True),
            ]
        # "!=" / "not in": invert the positive matching above.
        if all(values):
            return [
                "|",
                ("project_id", "=", False),
                ("project_id.allow_billable", "!=", True),
            ]
        return [("project_id.allow_billable", "=", True)]

    # ------------------------------------------------------------------
    # Task assignee auto-fill is dated-only (R8)
    # ------------------------------------------------------------------
    def _assign_task_assignee_resources(self):
        """Restrict the task-assignee resource auto-fill to dated shifts.

        Undated order remainder shifts stay open so Auto Plan can pick
        them up; only dated shifts adopt the task assignees' employee
        resources automatically.
        """
        dated = self.filtered("start_datetime")
        super(SaleProjectForecastPlanningSlot, dated)._assign_task_assignee_resources()

    # ------------------------------------------------------------------
    # Planning domain for project-scheduled actions
    # ------------------------------------------------------------------
    @api.model
    def _get_shifts_to_plan_domain(self, domain=None):
        """Domain selecting the shifts to plan in a project-scheduled view.

        Project-scoped planning actions run with ``default_project_id`` in
        context. Order shifts may not carry the project field yet, so the
        plain ``project_id`` condition is stripped from the incoming domain
        and replaced by the sales order items the project fetches from its
        tasks and direct links (R15). Stripping only applies to flat
        domains: operator tokens and other leaves are kept untouched.
        """
        domain = list(domain or [])
        default_project_id = self.env.context.get("default_project_id")
        if not default_project_id:
            return domain
        project = self.env["project.project"].browse(default_project_id).exists()
        if not project:
            return domain
        if not any(isinstance(leaf, str) for leaf in domain):
            domain = [
                leaf for leaf in domain
                if not (
                    isinstance(leaf, (list, tuple)) and leaf and leaf[0] == "project_id"
                )
            ]
        sale_lines = project._fetch_sale_order_items()
        domain.append(("sale_line_id", "in", sale_lines.ids))
        return domain

    # ------------------------------------------------------------------
    # Auto Plan: single task assignee priority (W3, A16)
    # ------------------------------------------------------------------
    def _get_employee_to_assign_priority_list(self) -> list[str]:
        """Auto-plan priorities with the task assignee right after the
        previous slot (W3, A16): a single-assignee task's employee beats
        the general role-matching candidates.
        """
        priorities = super()._get_employee_to_assign_priority_list()
        if "previous_slot" in priorities:
            priorities.insert(priorities.index("previous_slot") + 1, "task_assignee")
        else:
            priorities.insert(0, "task_assignee")
        return priorities

    def _get_employee_per_priority(self, priority, slot, all_resources):
        """Candidate resources for one priority key, plus task_assignee."""
        if priority == "task_assignee":
            return self._get_task_assignee_resources(slot, all_resources)
        return super()._get_employee_per_priority(priority, slot, all_resources)

    def _get_task_assignee_resources(self, slot, all_resources):
        """Resources of the sole task assignee holding an employee, if any.

        When the shift's task has exactly one assignee with an employee in
        the shift's company, that employee's resource is the preferred
        auto-plan candidate; any other outcome stays empty so the next
        priority key applies.
        """
        task = slot.task_id
        if not task:
            return self.env["resource.resource"]
        employees = self.env["hr.employee"].sudo().search([
            ("user_id", "in", task.user_ids.ids),
            ("company_id", "in", [slot.company_id.id, False]),
        ])
        if len(employees) != 1:
            return self.env["resource.resource"]
        resource = employees.resource_id
        if resource and resource.id in all_resources.ids:
            return resource
        return self.env["resource.resource"]