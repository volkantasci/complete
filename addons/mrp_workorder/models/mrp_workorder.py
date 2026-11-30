# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class MrpRoutingWorkcenter(models.Model):
    _inherit = "mrp.routing.workcenter"

    complete_step_template_ids = fields.One2many(
        comodel_name="complete.operation.step.template",
        inverse_name="operation_id",
        string="Shop Floor Instructions",
    )


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    def action_open_shop_floor(self):
        self.ensure_one()
        wc_id = self.workorder_ids[:1].workcenter_id.id if self.workorder_ids else False
        return {
            "type": "ir.actions.client",
            "tag": "complete_mrp_shop_floor_app",
            "name": self.env._("Shop Floor"),
            "params": {"workcenter_id": wc_id, "production_id": self.id},
        }


class MrpWorkorder(models.Model):
    _inherit = "mrp.workorder"

    complete_step_ids = fields.One2many(
        comodel_name="complete.workorder.step",
        inverse_name="workorder_id",
        string="Shop Floor Steps",
    )
    complete_steps_done = fields.Integer(
        string="Completed Steps",
        compute="_compute_complete_step_counts",
    )
    complete_steps_total = fields.Integer(
        string="Total Steps",
        compute="_compute_complete_step_counts",
    )

    @api.depends("complete_step_ids.result")
    def _compute_complete_step_counts(self):
        for wo in self:
            wo.complete_steps_total = len(wo.complete_step_ids)
            wo.complete_steps_done = len(
                wo.complete_step_ids.filtered(lambda s: s.result != "pending")
            )

    @api.model_create_multi
    def create(self, vals_list):
        workorders = super().create(vals_list)
        Step = self.env["complete.workorder.step"]
        to_create = []
        for wo in workorders:
            if wo.operation_id and wo.operation_id.complete_step_template_ids:
                for tmpl in wo.operation_id.complete_step_template_ids:
                    to_create.append({
                        "workorder_id": wo.id,
                        "sequence": tmpl.sequence,
                        "title": tmpl.title,
                        "step_type": tmpl.step_type,
                        "note": tmpl.note,
                        "norm_min": tmpl.norm_min,
                        "norm_max": tmpl.norm_max,
                    })
        if to_create:
            Step.create(to_create)
        return workorders

    def _serialize_shopfloor_card(self):
        self.ensure_one()
        prod = self.production_id
        components = [
            {
                "id": mv.id,
                "product_id": mv.product_id.id,
                "product_name": mv.product_id.display_name,
                "qty_demand": float(mv.product_uom_qty or 0.0),
                "qty_done": float(mv.quantity or 0.0),
                "uom_name": mv.uom_id.name or "",
            }
            for mv in prod.move_raw_ids.filtered(lambda m: m.state != "cancel")
        ]
        steps = [
            {
                "id": st.id,
                "sequence": st.sequence,
                "title": st.title,
                "step_type": st.step_type,
                "note": st.note or "",
                "norm_min": float(st.norm_min or 0.0),
                "norm_max": float(st.norm_max or 0.0),
                "measure_value": float(st.measure_value or 0.0),
                "result": st.result,
            }
            for st in self.complete_step_ids
        ]
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "production_id": prod.id,
            "production_name": prod.name,
            "product_id": prod.product_id.id,
            "product_name": prod.product_id.display_name,
            "workcenter_id": self.workcenter_id.id,
            "workcenter_name": self.workcenter_id.name,
            "qty_production": float(prod.product_qty or 0.0),
            "qty_produced": float(self.qty_produced or 0.0),
            "duration_expected": round(float(self.duration_expected or 0.0), 2),
            "duration": round(float(self.duration or 0.0), 2),
            "is_working": self.state == "progress",
            "steps_done": self.complete_steps_done,
            "steps_total": self.complete_steps_total,
            "steps": steps,
            "components": components,
        }

    @api.model
    def complete_shopfloor_dashboard(self, workcenter_id=False, production_id=False):
        """Return workcenter tabs and active workorder cards for the Shop Floor kiosk."""
        self.check_access("read")
        company = self.env.company
        workcenters = self.env["mrp.workcenter"].search(
            [("company_id", "in", [company.id, False])],
            order="sequence, id",
        )
        open_states = ("pending", "waiting", "ready", "progress")
        wc_tabs = []
        for wc in workcenters:
            cnt = self.search_count([
                ("workcenter_id", "=", wc.id),
                ("state", "in", open_states),
            ])
            wc_tabs.append({
                "id": wc.id,
                "name": wc.name,
                "code": wc.code or "",
                "open_count": cnt,
            })

        domain = [
            ("company_id", "=", company.id),
            ("state", "in", open_states),
        ]
        if workcenter_id:
            domain.append(("workcenter_id", "=", int(workcenter_id)))
        if production_id:
            domain.append(("production_id", "=", int(production_id)))

        workorders = self.search(domain, order="date_start asc, id asc", limit=40)
        return {
            "company_name": company.name,
            "operator_name": self.env.user.name,
            "workcenters": wc_tabs,
            "active_workcenter_id": int(workcenter_id) if workcenter_id else False,
            "workorders": [wo._serialize_shopfloor_card() for wo in workorders],
        }

    @api.model
    def complete_shopfloor_start(self, workorder_id, workcenter_id=False):
        wo = self.browse(int(workorder_id)).exists()
        if not wo:
            raise UserError(self.env._("Work order not found."))
        wo.check_access("write")
        wo.button_start()
        return {
            "status": "success",
            "message": self.env._("Started %s (%s).", wo.name, wo.production_id.name),
            "dashboard": self.complete_shopfloor_dashboard(workcenter_id=workcenter_id),
        }

    @api.model
    def complete_shopfloor_pause(self, workorder_id, workcenter_id=False):
        wo = self.browse(int(workorder_id)).exists()
        if not wo:
            raise UserError(self.env._("Work order not found."))
        wo.check_access("write")
        wo.button_pending()
        return {
            "status": "info",
            "message": self.env._("Paused %s.", wo.name),
            "dashboard": self.complete_shopfloor_dashboard(workcenter_id=workcenter_id),
        }

    @api.model
    def complete_shopfloor_step(
        self, step_id, result="pass", measure_value=False, workcenter_id=False
    ):
        step = self.env["complete.workorder.step"].browse(int(step_id)).exists()
        if not step:
            raise UserError(self.env._("Work order step not found."))
        step.check_access("write")
        outcome = step.action_complete_step(result=result, measure_value=measure_value)
        return {
            "status": "success" if outcome == "pass" else "warning",
            "result": outcome,
            "message": self.env._("Step '%s': %s.", step.title, outcome.upper()),
            "dashboard": self.complete_shopfloor_dashboard(workcenter_id=workcenter_id),
        }

    @api.model
    def complete_shopfloor_scrap(
        self, workorder_id, product_id, scrap_qty=1.0, workcenter_id=False
    ):
        wo = self.browse(int(workorder_id)).exists()
        if not wo:
            raise UserError(self.env._("Work order not found."))
        wo.check_access("write")
        qty = float(scrap_qty or 0.0)
        if qty <= 0.0:
            raise UserError(self.env._("Scrap quantity must be positive."))
        product = self.env["product.product"].browse(int(product_id)).exists()
        if not product:
            raise UserError(self.env._("Product not found."))
        scrap_loc = self.env["stock.location"].search(
            [("scrap_location", "=", True), ("company_id", "in", [wo.company_id.id, False])],
            limit=1,
        )
        if not scrap_loc:
            raise UserError(self.env._("No scrap location configured for company."))
        scrap = self.env["stock.move"].create({
            "product_id": product.id,
            "product_uom_qty": qty,
            "quantity": qty,
            "uom_id": product.uom_id.id,
            "production_id": wo.production_id.id,
            "workorder_id": wo.id,
            "company_id": wo.company_id.id,
            "location_id": wo.production_id.location_src_id.id,
            "location_dest_id": scrap_loc.id,
            "is_scrap": True,
        })
        scrap._action_scrap()
        return {
            "status": "warning",
            "scrap_id": scrap.id,
            "message": self.env._("Scrapped %g %s.", qty, product.display_name),
            "dashboard": self.complete_shopfloor_dashboard(workcenter_id=workcenter_id),
        }

    @api.model
    def complete_shopfloor_finish(self, workorder_id, workcenter_id=False):
        wo = self.browse(int(workorder_id)).exists()
        if not wo:
            raise UserError(self.env._("Work order not found."))
        wo.check_access("write")
        failed_steps = wo.complete_step_ids.filtered(lambda s: s.result == "fail")
        if failed_steps:
            raise UserError(
                self.env._(
                    "Cannot finish work order while quality steps are failed: %s.",
                    ", ".join(failed_steps.mapped("title")),
                )
            )
        if wo.state not in ("progress", "done"):
            wo.button_start()
        if wo.production_id and not wo.production_id.qty_producing:
            wo.production_id.qty_producing = wo.production_id.product_qty
        wo.button_finish()
        return {
            "status": "success",
            "message": self.env._("Completed %s (%s).", wo.name, wo.production_id.name),
            "dashboard": self.complete_shopfloor_dashboard(workcenter_id=workcenter_id),
        }

    def action_add_quick_step(self, title, step_type="instructions", note=""):
        self.ensure_one()
        self.write({
            "complete_step_ids": [
                Command.create({
                    "title": title,
                    "step_type": step_type,
                    "note": note,
                })
            ]
        })
