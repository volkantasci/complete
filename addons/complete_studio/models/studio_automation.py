# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Declarative automation rule builder deploying native Odoo base.automation rules."""

from odoo import Command, fields, models
from odoo.exceptions import UserError


class CompleteStudioAutomation(models.Model):
    _name = "complete.studio.automation"
    _description = "Studio Automation Rule Blueprint"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(required=True, tracking=True)
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    model_name = fields.Char(related="model_id.model", store=True, readonly=True)
    trigger = fields.Selection(
        selection=[
            ("on_create", "On Creation"),
            ("on_create_or_write", "On Creation & Update"),
            ("on_archive", "On Archive"),
            ("on_unarchive", "On Unarchive"),
            ("on_unlink", "On Deletion"),
        ],
        default="on_create_or_write",
        required=True,
    )
    filter_domain = fields.Char(
        string="Apply On Domain",
        default="[]",
        help="Optional Odoo domain restricting which records trigger this rule.",
    )
    action_kind = fields.Selection(
        selection=[
            ("update_field", "Update Field Value"),
            ("post_note", "Post Internal Note"),
            ("schedule_activity", "Schedule Follow-Up Activity"),
            ("python_code", "Custom Python Snippet"),
        ],
        default="post_note",
        required=True,
    )
    target_field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Field to Update",
        domain="[('model_id', '=', model_id), ('readonly', '=', False)]",
    )
    target_value = fields.Char(string="New Value")
    note_summary = fields.Char(string="Note / Activity Summary")
    note_body = fields.Text(string="Message / Activity Body")
    python_code = fields.Text(string="Python Code")
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("active", "Deployed"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    automation_id = fields.Many2one(
        comodel_name="base.automation",
        string="Odoo Automation Rule",
        readonly=True,
        copy=False,
    )

    def _compile_server_action_code(self) -> str:
        self.ensure_one()
        if self.action_kind == "update_field":
            if not self.target_field_id:
                raise UserError(self.env._("Select a target field to update."))
            fname = self.target_field_id.name
            val = self.target_value or ""
            if self.target_field_id.ttype == "boolean":
                py_val = repr(val.strip().lower() in ("1", "true", "yes"))
            elif self.target_field_id.ttype == "integer":
                py_val = str(int(val or 0))
            elif self.target_field_id.ttype == "float":
                py_val = str(float(val or 0.0))
            else:
                py_val = repr(val)
            return f"for rec in records:\n    rec.write({{{fname!r}: {py_val}}})\n"
        if self.action_kind == "post_note":
            body = self.note_body or self.note_summary or self.name
            return (
                "for rec in records:\n"
                f"    rec.message_post(body={body!r}, subtype_xmlid='mail.mt_note')\n"
            )
        if self.action_kind == "schedule_activity":
            summary = self.note_summary or self.name
            note = self.note_body or ""
            return (
                "for rec in records:\n"
                f"    rec.activity_schedule(summary={summary!r}, note={note!r})\n"
            )
        if not (self.python_code or "").strip():
            raise UserError(self.env._("Provide Python code for custom automation."))
        return self.python_code

    def action_deploy(self):
        """Create or update the live base.automation and ir.actions.server records."""
        Automation = self.env["base.automation"].sudo()
        for rule in self:
            code = rule._compile_server_action_code()
            action_vals = {
                "name": f"[Studio] {rule.name}",
                "model_id": rule.model_id.id,
                "state": "code",
                "code": code,
            }
            if rule.automation_id:
                rule.automation_id.write(
                    {
                        "name": f"[Studio] {rule.name}",
                        "model_id": rule.model_id.id,
                        "trigger": rule.trigger,
                        "filter_domain": rule.filter_domain or "[]",
                        "active": True,
                        "action_server_ids": [
                            Command.clear(),
                            Command.create(action_vals),
                        ],
                    }
                )
            else:
                auto = Automation.create(
                    {
                        "name": f"[Studio] {rule.name}",
                        "model_id": rule.model_id.id,
                        "trigger": rule.trigger,
                        "filter_domain": rule.filter_domain or "[]",
                        "active": True,
                        "action_server_ids": [Command.create(action_vals)],
                    }
                )
                rule.automation_id = auto.id
            rule.write({"state": "active"})
        return True

    def action_disable(self):
        for rule in self:
            if rule.automation_id:
                rule.automation_id.sudo().write({"active": False})
            rule.write({"state": "draft"})
        return True
