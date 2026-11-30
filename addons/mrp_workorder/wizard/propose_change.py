# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from markupsafe import Markup
from odoo import api, fields, models


class ProposeChange(models.TransientModel):
    _name = "propose.change"
    _description = "Shop Floor Instruction Change Proposal"

    workorder_id = fields.Many2one(
        comodel_name="mrp.workorder",
        string="Work Order",
        required=True,
        ondelete="cascade",
    )
    step_id = fields.Many2one(
        comodel_name="quality.check",
        string="Step to Update",
        domain="[('workorder_id', '=', workorder_id)]",
    )
    change_type = fields.Selection(
        selection=[
            ("update_step", "Update Instructions"),
            ("remove_step", "Delete a Step"),
            ("set_picture", "Add a New Picture"),
        ],
        string="Change Type",
        default="update_step",
        required=True,
    )
    title = fields.Char(string="Title")
    note = fields.Html(string="New Instructions")
    comment = fields.Text(string="Reason / Comment")
    picture = fields.Binary(string="Picture", attachment=False)

    @api.onchange("step_id")
    def _onchange_step_id(self):
        if self.step_id:
            self.title = self.step_id.title or self.step_id.name
            self.note = self.step_id.note or ""

    def process(self):
        self.ensure_one()
        wo = self.workorder_id
        step = self.step_id
        bom = wo.production_id.bom_id if wo.production_id else False
        attachments = []

        if self.change_type == "update_step" and step:
            vals = {}
            if self.title:
                vals["title"] = self.title
            if self.note is not False:
                vals["note"] = self.note
            if vals:
                step.write(vals)
            summary = self.env._(
                "Updated instructions for step '%s'",
                self.title or step.title or step.name,
            )
        elif self.change_type == "remove_step" and step:
            step_label = step.title or step.name
            if not step.point_id:
                step.unlink()
            else:
                step.unlink()
            summary = self.env._("Proposed removing step '%s'", step_label)
        elif self.change_type == "set_picture":
            if step and self.picture:
                step.write({"picture": self.picture})
            if self.picture:
                raw = (
                    self.picture.raw
                    if hasattr(self.picture, "raw")
                    else base64.b64decode(self.picture)
                )
                attachments.append(("shop_floor_picture.png", raw))
            summary = self.env._(
                "Proposed attaching a new picture to step '%s'",
                (step.title or step.name) if step else (self.title or wo.name),
            )
        else:
            summary = self.env._("Submitted instruction feedback for %s", wo.name)

        if bom:
            body = Markup("<p><strong>Shop Floor feedback</strong> (%s — %s): %s</p>") % (
                wo.production_id.name,
                wo.name,
                summary,
            )
            if self.comment:
                body += Markup("<p><em>Reason:</em> %s</p>") % self.comment
            if self.change_type == "update_step" and self.note:
                body += Markup("<div>%s</div>") % Markup(self.note)
            bom.message_post(body=body, attachments=attachments)

        return {"type": "ir.actions.act_window_close"}
