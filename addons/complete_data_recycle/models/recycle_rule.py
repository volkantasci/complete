# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval


class CompleteRecycleRule(models.Model):
    _name = "complete.recycle.rule"
    _description = "Data Retention & Recycle Rule"
    _order = "name, id"

    name = fields.Char(string="Rule Name", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    res_model_name = fields.Char(related="res_model_id.model", store=True, readonly=True)
    domain = fields.Char(string="Filter Domain", default="[]")
    time_field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Date Field",
        domain="[('model_id', '=', res_model_id), ('ttype', 'in', ('date', 'datetime'))]",
        ondelete="set null",
    )
    delta = fields.Integer(string="Older Than", default=0)
    delta_unit = fields.Selection(
        selection=[
            ("days", "Days"),
            ("weeks", "Weeks"),
            ("months", "Months"),
            ("years", "Years"),
        ],
        string="Unit",
        default="months",
        required=True,
    )
    recycle_mode = fields.Selection(
        selection=[
            ("manual", "Review Queue (Manual)"),
            ("automatic", "Automatic Execution"),
        ],
        string="Execution Mode",
        default="manual",
        required=True,
    )
    recycle_action = fields.Selection(
        selection=[
            ("archive", "Archive"),
            ("unlink", "Delete Permanently"),
        ],
        string="Action",
        default="archive",
        required=True,
    )
    record_ids = fields.One2many(
        comodel_name="complete.recycle.record",
        inverse_name="rule_id",
        string="Queued Records",
    )
    pending_count = fields.Integer(compute="_compute_pending_count", string="Pending")

    @api.depends("record_ids.state")
    def _compute_pending_count(self):
        for rule in self:
            rule.pending_count = len(rule.record_ids.filtered(lambda r: r.state == "pending"))

    def _compute_cutoff(self):
        self.ensure_one()
        now = fields.Datetime.now()
        if self.delta <= 0:
            return now
        if self.delta_unit == "days":
            return now - timedelta(days=self.delta)
        if self.delta_unit == "weeks":
            return now - timedelta(weeks=self.delta)
        if self.delta_unit == "months":
            return now - relativedelta(months=self.delta)
        return now - relativedelta(years=self.delta)

    def _build_search_domain(self):
        self.ensure_one()
        try:
            dom = list(safe_eval(self.domain or "[]"))
        except Exception as exc:
            raise UserError(self.env._("Invalid domain on rule '%s': %s", self.name, exc)) from exc
        if self.time_field_id and self.delta > 0:
            cutoff = self._compute_cutoff()
            val = cutoff.date() if self.time_field_id.ttype == "date" else cutoff
            dom.append((self.time_field_id.name, "<=", val))
        return dom

    def action_scan_records(self):
        """Evaluate rules, queue matching records, or recycle automatically."""
        Queue = self.env["complete.recycle.record"]
        total_found = 0
        for rule in self:
            model_name = rule.res_model_name
            if not model_name or model_name not in self.env:
                continue
            Target = self.env[model_name]
            dom = rule._build_search_domain()
            matches = Target.search(dom, limit=500)
            existing_ids = set(
                Queue.search([
                    ("rule_id", "=", rule.id),
                    ("state", "in", ("pending", "discarded")),
                ]).mapped("res_id")
            )
            new_records = Queue
            for rec in matches:
                if rec.id in existing_ids:
                    continue
                new_records |= Queue.create({
                    "rule_id": rule.id,
                    "res_model_name": model_name,
                    "res_id": rec.id,
                    "res_name": rec.display_name or f"{model_name},{rec.id}",
                    "company_id": rule.company_id.id or self.env.company.id,
                })
                total_found += 1
            if rule.recycle_mode == "automatic" and new_records:
                new_records.action_validate()
        return total_found

    @api.model
    def _cron_run_recycle_rules(self):
        self.search([("active", "=", True)]).action_scan_records()
        self.env["complete.cleaning.rule"].search([("active", "=", True)]).action_scan_cleaning()


class CompleteRecycleRecord(models.Model):
    _name = "complete.recycle.record"
    _description = "Queued Data Recycle Record"
    _order = "create_date desc, id desc"

    rule_id = fields.Many2one(
        comodel_name="complete.recycle.rule",
        string="Recycle Rule",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )
    res_model_name = fields.Char(string="Model", required=True, readonly=True)
    res_id = fields.Integer(string="Record ID", required=True, readonly=True)
    res_name = fields.Char(string="Record", required=True, readonly=True)
    recycle_action = fields.Selection(related="rule_id.recycle_action", readonly=True)
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("validated", "Recycled"),
            ("discarded", "Discarded"),
        ],
        string="Status",
        default="pending",
        required=True,
    )
    processed_on = fields.Datetime(string="Processed On", readonly=True)

    def action_validate(self):
        for item in self.filtered(lambda r: r.state == "pending"):
            if item.res_model_name in self.env:
                target = self.env[item.res_model_name].browse(item.res_id).exists()
                if target:
                    if item.rule_id.recycle_action == "archive" and "active" in target._fields:
                        target.write({"active": False})
                    else:
                        target.unlink()
            item.write({"state": "validated", "processed_on": datetime.now()})
        return True

    def action_discard(self):
        self.filtered(lambda r: r.state == "pending").write({
            "state": "discarded",
            "processed_on": fields.Datetime.now(),
        })
        return True
