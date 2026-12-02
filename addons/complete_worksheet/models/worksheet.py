# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class CompleteWorksheetTemplate(models.Model):
    _name = "complete.worksheet.template"
    _description = "Worksheet Template"
    _order = "name, id"

    name = fields.Char(string="Template Name", required=True)
    code = fields.Char(string="Code")
    target_domain = fields.Selection(
        selection=[
            ("fieldservice", "Field Service"),
            ("maintenance", "Maintenance"),
            ("quality", "Quality Control"),
            ("general", "General"),
        ],
        string="Applies To",
        default="general",
        required=True,
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    description = fields.Text(string="Instructions")
    question_ids = fields.One2many(
        comodel_name="complete.worksheet.question",
        inverse_name="template_id",
        string="Checklist Questions",
        copy=True,
    )
    entry_ids = fields.One2many(
        comodel_name="complete.worksheet.entry",
        inverse_name="template_id",
        string="Entries",
    )
    entry_count = fields.Integer(compute="_compute_entry_count", string="Entries Count")

    @api.depends("entry_ids")
    def _compute_entry_count(self):
        for tmpl in self:
            tmpl.entry_count = len(tmpl.entry_ids)


class CompleteWorksheetQuestion(models.Model):
    _name = "complete.worksheet.question"
    _description = "Worksheet Template Question"
    _order = "sequence, id"

    template_id = fields.Many2one(
        comodel_name="complete.worksheet.template",
        string="Template",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Question / Field", required=True)
    field_type = fields.Selection(
        selection=[
            ("text", "Text"),
            ("number", "Number"),
            ("boolean", "Yes / No"),
            ("selection", "Choice"),
            ("date", "Date"),
        ],
        string="Answer Type",
        default="text",
        required=True,
    )
    selection_options = fields.Char(
        string="Choices (comma-separated)",
        help="Allowed values when Answer Type is Choice.",
    )
    required = fields.Boolean(string="Required", default=False)


class CompleteWorksheetEntry(models.Model):
    _name = "complete.worksheet.entry"
    _description = "Completed Worksheet"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default=lambda self: self.env._("New Worksheet"),
        tracking=True,
    )
    template_id = fields.Many2one(
        comodel_name="complete.worksheet.template",
        string="Worksheet Template",
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )
    partner_id = fields.Many2one(comodel_name="res.partner", string="Customer")
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Technician / Inspector",
        default=lambda self: self.env.user,
        tracking=True,
    )
    fsm_order_id = fields.Many2one(
        comodel_name="fsm.order",
        string="Field Service Order",
        ondelete="set null",
    )
    maintenance_request_id = fields.Many2one(
        comodel_name="maintenance.request",
        string="Maintenance Request",
        ondelete="set null",
    )
    quality_check_id = fields.Many2one(
        comodel_name="quality.check",
        string="Quality Check",
        ondelete="set null",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("completed", "Completed"),
            ("signed", "Signed"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    notes = fields.Text(string="Technician Notes")
    answer_ids = fields.One2many(
        comodel_name="complete.worksheet.answer",
        inverse_name="entry_id",
        string="Answers",
    )
    signed_by = fields.Char(string="Signed By", readonly=True)
    signed_on = fields.Datetime(string="Signed On", readonly=True)
    customer_signature = fields.Binary(string="Customer Signature", attachment=True)

    @api.model_create_multi
    def create(self, vals_list):
        entries = super().create(vals_list)
        for entry in entries:
            if entry.name == self.env._("New Worksheet") and entry.template_id:
                entry.name = f"{entry.template_id.name} #{entry.id}"
            if not entry.answer_ids and entry.template_id:
                entry._populate_answers_from_template()
        return entries

    def _populate_answers_from_template(self):
        self.ensure_one()
        cmds = [
            Command.create(
                {
                    "question_id": q.id,
                    "sequence": q.sequence,
                }
            )
            for q in self.template_id.question_ids
        ]
        if cmds:
            self.write({"answer_ids": cmds})

    def action_populate_questions(self):
        for entry in self:
            existing = set(entry.answer_ids.mapped("question_id").ids)
            missing = entry.template_id.question_ids.filtered(
                lambda q, seen=existing: q.id not in seen
            )
            if missing:
                entry.write(
                    {
                        "answer_ids": [
                            Command.create({"question_id": q.id, "sequence": q.sequence})
                            for q in missing
                        ]
                    }
                )

    def action_complete(self):
        for entry in self:
            missing = []
            for ans in entry.answer_ids:
                if not ans.required:
                    continue
                if ans.field_type == "text" and not (ans.value_text or "").strip():
                    missing.append(ans.question_name)
                elif ans.field_type == "selection" and not (ans.value_text or "").strip():
                    missing.append(ans.question_name)
                elif ans.field_type == "date" and not ans.value_date:
                    missing.append(ans.question_name)
                elif ans.field_type == "number" and ans.value_number is False:
                    missing.append(ans.question_name)
            if missing:
                raise UserError(
                    self.env._(
                        "Please answer all required worksheet questions before completing: %s.",
                        ", ".join(missing),
                    )
                )
            entry.state = "completed"
        return True

    def action_sign(self, signed_by=None, signature=None):
        self.ensure_one()
        if self.state == "draft":
            self.action_complete()
        signer = signed_by or self.signed_by or self.partner_id.name or self.env.user.name
        vals = {
            "state": "signed",
            "signed_by": signer,
            "signed_on": fields.Datetime.now(),
        }
        if signature:
            vals["customer_signature"] = signature
        self.write(vals)
        return True

    def action_reset_draft(self):
        self.write({"state": "draft"})
        return True


class CompleteWorksheetAnswer(models.Model):
    _name = "complete.worksheet.answer"
    _description = "Worksheet Answer Line"
    _order = "sequence, id"

    entry_id = fields.Many2one(
        comodel_name="complete.worksheet.entry",
        string="Worksheet",
        required=True,
        ondelete="cascade",
    )
    question_id = fields.Many2one(
        comodel_name="complete.worksheet.question",
        string="Question",
        required=True,
        ondelete="restrict",
    )
    sequence = fields.Integer(default=10)
    question_name = fields.Char(related="question_id.name", readonly=True)
    field_type = fields.Selection(related="question_id.field_type", readonly=True)
    required = fields.Boolean(related="question_id.required", readonly=True)
    value_text = fields.Char(string="Text / Choice Answer")
    value_number = fields.Float(string="Numeric Value")
    value_boolean = fields.Boolean(string="Yes / No")
    value_date = fields.Date(string="Date")
    display_answer = fields.Char(compute="_compute_display_answer", string="Answer")

    @api.depends("field_type", "value_text", "value_number", "value_boolean", "value_date")
    def _compute_display_answer(self):
        for ans in self:
            if ans.field_type == "boolean":
                ans.display_answer = self.env._("Yes") if ans.value_boolean else self.env._("No")
            elif ans.field_type == "number":
                ans.display_answer = str(ans.value_number)
            elif ans.field_type == "date":
                ans.display_answer = ans.value_date.isoformat() if ans.value_date else ""
            else:
                ans.display_answer = ans.value_text or ""
