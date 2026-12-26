# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import RedirectWarning, UserError


class MrpWorkorder(models.Model):
    _inherit = "mrp.workorder"

    quality_point_ids = fields.Many2many(
        comodel_name="quality.point",
        string="Step Templates",
        compute="_compute_quality_point_ids",
        store=True,
    )
    quality_point_count = fields.Integer(
        string="Instructions Count",
        compute="_compute_quality_point_count",
    )
    check_ids = fields.One2many(
        comodel_name="quality.check",
        inverse_name="workorder_id",
        string="Steps",
    )
    current_quality_check_id = fields.Many2one(
        comodel_name="quality.check",
        string="Current Step",
        ondelete="set null",
    )
    quality_check_todo = fields.Boolean(
        string="Pending Steps",
        compute="_compute_quality_check_flags",
    )
    quality_check_fail = fields.Boolean(
        string="Failed Steps",
        compute="_compute_quality_check_flags",
    )
    is_last_unfinished_wo = fields.Boolean(
        string="Last Unfinished Work Order",
        compute="_compute_is_last_unfinished_wo",
    )
    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        relation="mrp_workorder_active_employee_rel",
        column1="workorder_id",
        column2="employee_id",
        string="Working Operators",
        copy=False,
    )
    employee_assigned_ids = fields.Many2many(
        comodel_name="hr.employee",
        relation="mrp_workorder_assigned_employee_rel",
        column1="workorder_id",
        column2="employee_id",
        string="Assigned Operators",
        tracking=True,
    )
    allowed_employees = fields.Many2many(
        related="workcenter_id.employee_ids",
        readonly=True,
    )
    all_employees_allowed = fields.Boolean(
        string="All Employees Allowed",
        compute="_compute_all_employees_allowed",
    )
    employee_costs_hour = fields.Float(
        string="Employee Cost Snapshot",
        default=0.0,
    )
    product_description_variants = fields.Char(
        related="production_id.product_description_variants",
        readonly=True,
    )

    @api.depends(
        "operation_id.quality_point_ids",
        "operation_id.quality_point_ids.active",
        "operation_id.quality_point_ids.product_ids",
        "operation_id.quality_point_ids.product_category_ids",
        "production_id.product_id",
        "company_id",
    )
    def _compute_quality_point_ids(self):
        for wo in self:
            if not wo.operation_id:
                wo.quality_point_ids = False
                continue
            wo_prod = wo.production_id
            pts = wo.operation_id.quality_point_ids.filtered(
                lambda p, prod=wo_prod: p.active and (not prod or p._matches_production(prod))
            )
            wo.quality_point_ids = pts

    @api.depends("operation_id.quality_point_ids")
    def _compute_quality_point_count(self):
        for wo in self:
            wo.quality_point_count = (
                len(wo.operation_id.quality_point_ids) if wo.operation_id else 0
            )

    @api.depends("check_ids.quality_state")
    def _compute_quality_check_flags(self):
        for wo in self:
            states = set(wo.check_ids.mapped("quality_state"))
            wo.quality_check_todo = "none" in states
            wo.quality_check_fail = "fail" in states

    @api.depends("production_id.workorder_ids.state", "state")
    def _compute_is_last_unfinished_wo(self):
        for wo in self:
            if not wo.production_id or wo.state in ("done", "cancel"):
                wo.is_last_unfinished_wo = False
                continue
            wo_id = wo.id
            others = wo.production_id.workorder_ids.filtered(
                lambda o, wid=wo_id: o.id != wid and o.state not in ("done", "cancel")
            )
            wo.is_last_unfinished_wo = not bool(others)

    @api.depends("workcenter_id.employee_ids")
    def _compute_all_employees_allowed(self):
        for wo in self:
            wo.all_employees_allowed = not bool(wo.workcenter_id.employee_ids)

    @api.model_create_multi
    def create(self, vals_list):
        workorders = super().create(vals_list)
        confirmed = workorders.filtered(
            lambda w: w.production_id and w.production_id.state not in ("draft", "cancel")
        )
        if confirmed:
            confirmed._create_checks()
        return workorders

    def _create_checks(self):
        """Instantiate doubly-linked quality.check chain from operation step templates."""
        Check = self.env["quality.check"]
        for wo in self:
            if wo.check_ids:
                continue
            points = wo.quality_point_ids.sorted(key=lambda p: (p.sequence, p.id))
            if not points:
                continue
            created = Check
            for pt in points:
                move = False
                comp = False
                comp_uom = False
                if pt.test_type == "register_consumed_materials" and pt.bom_line_id:
                    move = wo.production_id.move_raw_ids.filtered(
                        lambda m, bl=pt.bom_line_id: (
                            m.state != "cancel"
                            and (m.bom_line_id == bl or m.product_id == bl.product_id)
                        )
                    )[:1]
                    comp = move.product_id if move else pt.bom_line_id.product_id
                    comp_uom = move.uom_id if move else pt.bom_line_id.uom_id
                elif pt.test_type == "register_byproducts" and pt.byproduct_id:
                    move = wo.production_id.move_byproduct_ids.filtered(
                        lambda m, bp=pt.byproduct_id: (
                            m.state != "cancel"
                            and (m.byproduct_id == bp or m.product_id == bp.product_id)
                        )
                    )[:1]
                    comp = move.product_id if move else pt.byproduct_id.product_id
                    comp_uom = move.uom_id if move else pt.byproduct_id.uom_id

                chk = Check.create(
                    {
                        "title": pt.title or (comp.display_name if comp else pt.test_type_id.name),
                        "point_id": pt.id,
                        "test_type_id": pt.test_type_id.id,
                        "workorder_id": wo.id,
                        "production_id": wo.production_id.id,
                        "product_id": wo.product_id.id,
                        "company_id": wo.company_id.id,
                        "note": pt.note,
                        "worksheet_document": pt.worksheet_document,
                        "move_id": move.id if move else False,
                        "component_id": comp.id if comp else False,
                        "component_uom_id": comp_uom.id if comp_uom else False,
                        "product_label_format": pt.product_label_format or "4x12",
                        "lot_label_format": pt.lot_label_format or "4x12_lots",
                        "lot_ids": [Command.set(wo.production_id.lot_producing_ids.ids)]
                        if pt.test_type in ("register_production", "print_lot_label")
                        else [],
                    }
                )
                if created:
                    prev = created[-1]
                    prev.next_check_id = chk.id
                    chk.previous_check_id = prev.id
                created |= chk
            if created:
                wo.current_quality_check_id = created[0].id

    def _advance_current_check(self, after_check=None):
        """Point current_quality_check_id to the next pending check in chain order."""
        self.ensure_one()
        ordered = self.check_ids.ordered_checks()
        if not ordered:
            self.current_quality_check_id = False
            return
        if after_check and after_check in ordered:
            idx = list(ordered.ids).index(after_check.id)
            tail = ordered[idx + 1 :].filtered(lambda c: c.quality_state == "none")
            if tail:
                self.current_quality_check_id = tail[0].id
                return
        pending = ordered.filtered(lambda c: c.quality_state == "none")
        self.current_quality_check_id = pending[0].id if pending else False

    def _check_employee_allowed(self, employee):
        self.ensure_one()
        if not self.all_employees_allowed and employee not in self.allowed_employees:
            raise UserError(
                self.env._(
                    "Operator %(emp)s is not authorized to run operations at %(wc)s.",
                    emp=employee.name,
                    wc=self.workcenter_id.name,
                )
            )

    def _resolve_shop_floor_operator(self):
        Emp = self.env["hr.employee"]
        connected = Emp._get_sf_connected_ids()
        owner_id = Emp._get_sf_session_owner_id()
        if not connected or not owner_id:
            raise UserError(
                self.env._("Select and log in an active operator before working on this operation.")
            )
        emp = Emp.sudo().browse(owner_id).exists()
        if not emp:
            raise UserError(
                self.env._("Select and log in an active operator before working on this operation.")
            )
        return emp

    def _resolve_backend_employee(self):
        emp = self.env.user.employee_id
        if emp:
            return emp
        if self.env.user.has_group("hr.group_hr_user"):
            action = self.env["ir.actions.actions"]._for_xml_id("hr.open_view_employee_list_my")
            raise RedirectWarning(
                self.env._(
                    "Your user account must be linked to an employee profile "
                    "before tracking work order time."
                ),
                action["id"],
                self.env._("Create Employee"),
            )
        raise UserError(
            self.env._(
                "Your user account is not linked to an employee. "
                "Contact an administrator to link one."
            )
        )

    def _prepare_timeline_vals(self, duration, date_start, date_end=False, employee_id=None):
        vals = super()._prepare_timeline_vals(
            duration, date_start, date_end=date_end, employee_id=employee_id
        )
        if employee_id:
            vals["employee_id"] = int(employee_id)
        else:
            owner_id = self.env["hr.employee"]._get_sf_session_owner_id()
            if owner_id:
                vals["employee_id"] = owner_id
            elif self.env.user.employee_id:
                vals["employee_id"] = self.env.user.employee_id.id
        return vals

    def button_start(self, raise_on_invalid_state=False):
        if self.env.context.get("mrp_display"):
            emp = self._resolve_shop_floor_operator()
            for wo in self:
                if wo.state in ("done", "cancel"):
                    if raise_on_invalid_state:
                        continue
                    raise UserError(self.env._("Cannot start a finished or cancelled work order."))
                wo._check_employee_allowed(emp)
                wo.write(
                    {
                        "employee_ids": [Command.link(emp.id)],
                        "employee_assigned_ids": [Command.link(emp.id)],
                    }
                )
                wo.start_employee(emp.id)
            return True

        # Backend start: enforce employee linkage unless explicitly bypassed
        if not self.env.context.get("skip_employee_check"):
            emp = self._resolve_backend_employee()
            for wo in self:
                if wo.state not in ("done", "cancel"):
                    wo._check_employee_allowed(emp)
        return super().button_start(raise_on_invalid_state=raise_on_invalid_state)

    def start_employee(self, employee_id):
        emp = self.env["hr.employee"].sudo().browse(int(employee_id)).exists()
        if not emp:
            raise UserError(self.env._("Operator not found."))
        now = fields.Datetime.now()
        Productivity = self.env["mrp.workcenter.productivity"]
        for wo in self:
            if wo.state in ("done", "cancel"):
                raise UserError(self.env._("Cannot start a finished or cancelled work order."))
            wo._check_employee_allowed(emp)
            already_open = Productivity.search(
                [
                    ("workorder_id", "=", wo.id),
                    ("employee_id", "=", emp.id),
                    ("date_end", "=", False),
                ],
                limit=1,
            )
            if not already_open:
                if wo.qty_producing == 0 and not wo.production_bom_id.continuous:
                    wo.qty_producing = wo.qty_remaining or wo.qty_to_produce
                Productivity.create(wo._prepare_timeline_vals(wo.duration, now, employee_id=emp.id))
            wo.write(
                {
                    "employee_ids": [Command.link(emp.id)],
                    "employee_assigned_ids": [Command.link(emp.id)],
                }
            )
            if wo.production_id and wo.production_id.state != "progress":
                wo.production_id.with_context(force_date=True).write({"date_start": now})
            if wo.state != "progress":
                vals = {"state": "progress", "date_start": now}
                if not wo.leave_id:
                    vals["date_finished"] = wo._calculate_date_finished(now)
                wo.with_context(bypass_duration_calculation=True).write(vals)
        return True

    def stop_employee(self, employee_ids):
        if isinstance(employee_ids, int):
            emp_ids = [employee_ids]
        else:
            emp_ids = [int(eid) for eid in (employee_ids or []) if eid]
        if not emp_ids:
            return True
        open_logs = self.env["mrp.workcenter.productivity"].search(
            [
                ("workorder_id", "in", self.ids),
                ("employee_id", "in", emp_ids),
                ("date_end", "=", False),
            ]
        )
        if open_logs:
            open_logs._close()
        for wo in self:
            wo.write({"employee_ids": [Command.unlink(eid) for eid in emp_ids]})
        return True

    def get_employee_duration(self, employee_id):
        """Return (closed_minutes, open_minutes) for employee_id on this work order."""
        self.ensure_one()
        emp_id = int(employee_id)
        now = fields.Datetime.now()
        logs = self.time_ids.filtered(lambda t: t.employee_id.id == emp_id)
        closed_min = sum(t.duration or 0.0 for t in logs if t.date_end)
        open_min = 0.0
        for t in logs.filtered(lambda x: not x.date_end and x.date_start):
            open_min += max(0.0, (now - t.date_start).total_seconds() / 60.0)
        return (closed_min, open_min)

    def set_employee_duration(self, employee_id, duration):
        """Pause any active timer for employee_id and set total logged duration in minutes."""
        self.ensure_one()
        emp_id = int(employee_id)
        target = max(0.0, float(duration or 0.0))
        self.stop_employee([emp_id])
        self._set_duration(employee_id=emp_id, employee_duration=target)
        return True

    def verify_quality_checks(self):
        """Auto-pass routine steps from simplified flows; block if mandatory steps remain."""
        auto_passable = {"instructions", "register_consumed_materials", "register_byproducts"}
        for wo in self:
            pending = wo.check_ids.filtered(lambda c: c.quality_state == "none")
            if not pending:
                continue
            required_pending = pending.filtered(lambda c: c.test_type not in auto_passable)
            if required_pending:
                titles = ", ".join(required_pending.mapped(lambda c: c.title or c.name))
                raise UserError(
                    self.env._(
                        "Complete all mandatory work order checks before finishing: %s.",
                        titles,
                    )
                )
            routine = pending.filtered(lambda c: c.test_type in auto_passable)
            if routine:
                routine.write({"quality_state": "pass"})
        return True

    def set_qty_producing(self):
        """Propagate qty_produced to MO (non-continuous BOMs) and record Register Production."""
        Check = self.env["quality.check"]
        tt_reg = self.env.ref(
            "mrp_workorder.test_type_register_production", raise_if_not_found=False
        )
        for wo in self:
            mo = wo.production_id
            if mo and not mo.bom_id.continuous:
                mo.qty_producing = wo.qty_produced
            reg_checks = wo.check_ids.ordered_checks().filtered(
                lambda c: c.test_type == "register_production" and c.quality_state == "none"
            )
            if reg_checks:
                chk = reg_checks[0]
                if mo and mo.lot_producing_ids:
                    chk.lot_ids = [Command.set(mo.lot_producing_ids.ids)]
                chk.action_next()
            elif tt_reg and not wo.check_ids.filtered(
                lambda c: c.test_type == "register_production"
            ):
                ordered = wo.check_ids.ordered_checks()
                first_old = ordered[0] if ordered else False
                emp = wo.employee_ids[:1] or self.env.user.employee_id
                new_chk = Check.create(
                    {
                        "title": self.env._("Register Production"),
                        "test_type_id": tt_reg.id,
                        "workorder_id": wo.id,
                        "production_id": mo.id if mo else False,
                        "product_id": wo.product_id.id,
                        "company_id": wo.company_id.id,
                        "quality_state": "pass",
                        "employee_id": emp.id if emp else False,
                        "lot_ids": [Command.set(mo.lot_producing_ids.ids)] if mo else [],
                        "next_check_id": first_old.id if first_old else False,
                    }
                )
                if first_old:
                    first_old.previous_check_id = new_chk.id
                wo._advance_current_check()
        return True

    def _record_default_productivity_if_empty(self, employee=False):
        self.ensure_one()
        if self.time_ids:
            return
        loss = self.env["mrp.workcenter.productivity.loss"].search(
            [("loss_type", "=", "productive")], limit=1
        )
        if not loss:
            raise UserError(
                self.env._(
                    "No productivity loss record with category 'Productive' exists. "
                    "Define one under Manufacturing Configuration before finishing work orders."
                )
            )
        end_dt = fields.Datetime.now().replace(microsecond=0)
        mins = float(self.duration_expected or 0.0)
        start_dt = (end_dt - timedelta(minutes=mins)).replace(microsecond=0)
        vals = {
            "workorder_id": self.id,
            "workcenter_id": self.workcenter_id.id,
            "description": self.env._(
                "Recorded on completion: %s", employee.name if employee else self.env.user.name
            ),
            "loss_id": loss.id,
            "date_start": start_dt,
            "date_end": end_dt,
            "user_id": self.env.user.id,
            "company_id": self.company_id.id,
        }
        if employee:
            vals["employee_id"] = employee.id
        elif self.env.user.employee_id:
            vals["employee_id"] = self.env.user.employee_id.id
        self.env["mrp.workcenter.productivity"].create(vals)

    def do_finish(self):
        """Complete work order from Shop Floor with operator, check, quantity, and log rules."""
        self.ensure_one()
        emp = False
        if self.env.context.get("mrp_display"):
            emp = self._resolve_shop_floor_operator()
            self._check_employee_allowed(emp)
        elif not self.env.context.get("skip_employee_check"):
            emp = self._resolve_backend_employee()
            self._check_employee_allowed(emp)

        # Ensure required checks are completed
        self.verify_quality_checks()

        mo = self.production_id
        # Reject explicit zero producing quantity on non-continuous BOMs
        if mo and not mo.bom_id.continuous:
            if self.env.context.get("enforce_nonzero_qty") and not (
                self.qty_produced or self.qty_producing
            ):
                raise UserError(
                    self.env._(
                        "Producing quantity must be greater than zero before recording production."
                    )
                )
            if self.qty_produced and not mo.qty_producing:
                mo.qty_producing = self.qty_produced

        # Check partial production backorder on first work order
        first_wo = (
            mo.workorder_ids.filtered(lambda w: w.state != "cancel").sorted("sequence")[:1]
            if mo
            else False
        )
        produced_qty = self.qty_produced or self.qty_producing or 0.0
        if (
            mo
            and first_wo == self
            and produced_qty > 0
            and mo.uom_id.compare(produced_qty, mo.product_qty) < 0
            and not self.env.context.get("skip_backorder")
        ):
            policy = mo.picking_type_id.create_backorder
            if policy == "ask":
                mo.qty_producing = produced_qty
                return mo.with_context(
                    sf_workorder_id=self.id,
                    sf_close_mo=bool(self.is_last_unfinished_wo and mo.picking_type_auto_close),
                    mrp_display=bool(self.env.context.get("mrp_display")),
                )._action_generate_backorder_wizard(mo)
            if policy == "always":
                mo.qty_producing = produced_qty
                mo._split_productions({mo: [produced_qty, mo.product_qty - produced_qty]})

        # End running timers and snapshot employee hourly cost
        self.end_all()
        self.write(
            {
                "employee_ids": [Command.clear()],
                "employee_costs_hour": float(self.workcenter_id.employee_costs_hour or 0.0),
            }
        )
        self._record_default_productivity_if_empty(employee=emp)
        return self.button_finish()

    def _compute_expected_operation_cost(self, without_employee_cost=False):
        base_cost = super()._compute_expected_operation_cost(
            without_employee_cost=without_employee_cost
        )
        if without_employee_cost:
            return base_cost
        ratio = float(self.operation_id.employee_ratio or 1.0) if self.operation_id else 1.0
        emp_cost = (
            (self.duration_expected / 60.0)
            * float(self.workcenter_id.employee_costs_hour or 0.0)
            * ratio
        )
        return base_cost + emp_cost

    def _compute_current_operation_cost(self):
        base_cost = super()._compute_current_operation_cost()
        labor_cost = sum(self.time_ids.mapped("total_cost"))
        return base_cost + labor_cost

    def action_open_mes(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("mrp_workorder.action_mrp_display")
        params = dict(action.get("params") or {})
        params.update(
            {
                "workcenter_id": self.workcenter_id.id,
                "production_id": self.production_id.id,
                "search_mo_name": self.production_id.name,
                "pinned_workorder_id": self.id,
                "clear_ready_filter": True,
                "include_blocked": True,
            }
        )
        action["params"] = params
        action["context"] = {
            "workcenter_id": self.workcenter_id.id,
            "production_id": self.production_id.id,
            "search_mo_name": self.production_id.name,
            "search_default_filter_ready": False,
            "search_default_ready": True,
            "search_default_progress": True,
            "search_default_blocked": True,
        }
        return action

    def action_add_step(self):
        self.ensure_one()
        view = self.env.ref("mrp_workorder.view_sf_quality_check_add_step_form")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Add a Step"),
            "res_model": "quality.check",
            "views": [[view.id, "form"]],
            "target": "new",
            "context": {
                "default_workorder_id": self.id,
                "default_production_id": self.production_id.id,
                "default_product_id": self.product_id.id,
                "default_company_id": self.company_id.id,
            },
        }

    def action_propose_change(self, change_type="update_step", check_id=False):
        self.ensure_one()
        view = self.env.ref("mrp_workorder.view_sf_propose_change_form")
        chk = (
            self.env["quality.check"].browse(int(check_id)).exists()
            if check_id
            else self.current_quality_check_id
        )
        ctx = {
            "default_workorder_id": self.id,
            "default_change_type": change_type,
        }
        if chk:
            ctx.update(
                {
                    "default_step_id": chk.id,
                    "default_title": chk.title or chk.name,
                    "default_note": chk.note or "",
                }
            )
        title_map = {
            "update_step": self.env._("Update Instructions"),
            "remove_step": self.env._("Delete a Step"),
            "set_picture": self.env._("Add a New Picture"),
        }
        return {
            "type": "ir.actions.act_window",
            "name": title_map.get(change_type, self.env._("Update Instructions")),
            "res_model": "propose.change",
            "views": [[view.id, "form"]],
            "target": "new",
            "context": ctx,
        }

    @api.model
    def get_shopfloor_limit(self):
        val = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("mrp_workorder.wo_shop_floor_maximum_card_count", 40)
        )
        return val if val and val > 0 else 40

    # ------------------------------------------------------------------
    # Gantt undo / reschedule rollback on exact planned dates (R13)
    # ------------------------------------------------------------------

    _GANTT_DATE_KEYS = ("date_start", "date_finished")

    def _web_gantt_get_undo_vals(self, vals):
        """Drop unchanged planned dates (one-second tolerance) from an undo value set.

        When the restore set carries both planned dates, a date whose stored value is
        within one second of the supplied value is left out of the payload and every
        non-date key is kept. When nothing is left to write, the original value set is
        returned unchanged so the complete dates are restored exactly.
        """
        self.ensure_one()
        values = dict(vals or {})
        if not all(key in values for key in self._GANTT_DATE_KEYS):
            return values
        filtered = {}
        for key, value in values.items():
            if key in self._GANTT_DATE_KEYS:
                stored = self[key]
                incoming = self._parse_gantt_datetime(value)
                if stored and incoming and abs(stored - incoming) <= timedelta(seconds=1):
                    continue
            filtered[key] = value
        return filtered or values

    @staticmethod
    def _parse_gantt_datetime(value):
        """Parse a Gantt datetime payload (with or without fractional seconds)."""
        if not value:
            return False
        if isinstance(value, datetime):
            return value
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1]
        text = text.replace("T", " ")
        try:
            return fields.Datetime.to_datetime(text)
        except (TypeError, ValueError):
            try:
                return datetime.fromisoformat(text)
            except ValueError:
                return False

    def gantt_undo_drag_drop(self, drag_kind, values=None):
        if drag_kind == "reschedule" and values:
            values = self._web_gantt_get_undo_vals(values)
        return super().gantt_undo_drag_drop(drag_kind, values=values)

    def action_rollback_scheduling(self, old_vals_per_pill_id):
        clean_vals = {}
        for key, old_values in (old_vals_per_pill_id or {}).items():
            if not old_values:
                clean_vals[key] = old_values
                continue
            record = self.browse(int(key)).exists()
            clean_vals[key] = (
                record._web_gantt_get_undo_vals(old_values) if record else old_values
            )
        return super().action_rollback_scheduling(clean_vals)
