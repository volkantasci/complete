# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class CompleteQualityAlertStage(models.Model):
    _name = "quality.alert.stage"
    _description = "Quality Issue Stage"
    _order = "sequence, id"
    _fold_name = "folded"

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(default=10)
    folded = fields.Boolean(string="Folded")
    done = fields.Boolean(string="Alert Solved")
    team_ids = fields.Many2many(
        "quality.alert.team",
        "quality_alert_stage_team_rel",
        "stage_id",
        "team_id",
        string="Quality Teams",
    )


class CompleteQualityReason(models.Model):
    _name = "quality.reason"
    _description = "Quality Alert Root Cause"
    _order = "name, id"

    name = fields.Char(string="Name", required=True, translate=True)


class CompleteQualityTag(models.Model):
    _name = "quality.tag"
    _description = "Quality Issue Tag"
    _order = "name, id"

    name = fields.Char(string="Tag Name", required=True, translate=True)
    color = fields.Integer(string="Color Index", default=1)


class CompleteQualityAlert(models.Model):
    _name = "quality.alert"
    _description = "Quality Issue Alert"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "priority desc, id desc"

    def _default_stage_id(self):
        return self.env["quality.alert.stage"].search([], order="sequence asc, id asc", limit=1)

    def _default_team_id(self):
        return self.env["quality.alert.team"].search(
            [("company_id", "in", [self.env.company.id, False])],
            order="company_id asc, sequence asc, id asc",
            limit=1,
        )

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    title = fields.Char(string="Title", tracking=True)
    description = fields.Html(string="Description")
    action_corrective = fields.Html(string="Corrective Actions")
    action_preventive = fields.Html(string="Preventive Actions")

    stage_id = fields.Many2one(
        "quality.alert.stage",
        string="Stage",
        default=_default_stage_id,
        group_expand="_read_group_stage_ids",
        tracking=True,
        index=True,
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
    product_id = fields.Many2one("product.product", string="Product", index=True)
    lot_ids = fields.Many2many(
        "stock.lot",
        "quality_alert_stock_lot_rel",
        "alert_id",
        "lot_id",
        string="Lot/Serial",
    )
    picking_id = fields.Many2one("stock.picking", string="Picking", index=True)
    check_id = fields.Many2one("quality.check", string="Quality Check", index=True)
    partner_id = fields.Many2one("res.partner", string="Partner", index=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    reason_id = fields.Many2one("quality.reason", string="Root Cause", tracking=True)
    tag_ids = fields.Many2many(
        "quality.tag",
        "quality_alert_tag_rel",
        "alert_id",
        "tag_id",
        string="Tags",
    )
    priority = fields.Selection(
        [("0", "Normal"), ("1", "Low"), ("2", "High"), ("3", "Very High")],
        string="Priority",
        default="0",
        tracking=True,
    )
    date_assign = fields.Datetime(string="Date Assigned", default=fields.Datetime.now)
    date_close = fields.Datetime(string="Close Date", readonly=True, copy=False)

    @api.depends("name", "title")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.name} - {rec.title}" if rec.title else (rec.name or "")

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        team_id = self.env.context.get("default_team_id")
        if team_id:
            dom = ["|", ("team_ids", "=", False), ("team_ids", "in", [team_id])]
        else:
            dom = []
        return stages.sudo().search(dom, order="sequence asc, id asc")

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        now = fields.Datetime.now()
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == _("New"):
                vals["name"] = seq.next_by_code("quality.alert") or _("New")
            if vals.get("stage_id"):
                st = self.env["quality.alert.stage"].browse(vals["stage_id"])
                if st.done and not vals.get("date_close"):
                    vals["date_close"] = now
        return super().create(vals_list)

    def write(self, vals):
        if "stage_id" in vals and vals["stage_id"]:
            st = self.env["quality.alert.stage"].browse(vals["stage_id"])
            if st.done and "date_close" not in vals:
                vals = dict(vals, date_close=fields.Datetime.now())
            elif not st.done and "date_close" not in vals:
                vals = dict(vals, date_close=False)
        return super().write(vals)

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        defaults = dict(custom_values or {})
        defaults["name"] = _("New")
        defaults.setdefault("title", msg_dict.get("subject") or _("Inbound Quality Alert"))
        defaults.setdefault("description", msg_dict.get("body") or "")
        return super().message_new(msg_dict, custom_values=defaults)

    def action_see_check(self):
        self.ensure_one()
        if not self.check_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Check"),
            "res_model": "quality.check",
            "res_id": self.check_id.id,
            "view_mode": "form",
            "target": "current",
        }
