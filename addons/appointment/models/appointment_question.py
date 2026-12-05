# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

QUESTION_TYPE_SELECTION = [
    ("char", "Single line text"),
    ("text", "Multi-line text"),
    ("phone", "Phone Number"),
    ("select", "Dropdown (one answer)"),
    ("radio", "Radio (one answer)"),
    ("checkbox", "Checkboxes (multiple answers)"),
]


class AppointmentQuestion(models.Model):
    _name = "appointment.question"
    _description = "Appointment Question"
    _order = "sequence, id"

    active = fields.Boolean(string="Active", default=True)
    sequence = fields.Integer(string="Sequence", default=10)
    appointment_type_ids = fields.Many2many(
        "appointment.type",
        "appointment_type_appointment_question_rel",
        "appointment_question_id",
        "appointment_type_id",
        string="Appointment Types",
    )
    appointment_count = fields.Integer(
        string="Appointment Count",
        compute="_compute_appointment_count",
    )
    is_default = fields.Boolean(
        string="Default Question",
        default=False,
        help="Automatically include this question on newly created appointment types.",
    )
    is_reusable = fields.Boolean(
        string="Reusable",
        default=True,
        help="Allow selecting this question across multiple appointment types.",
    )
    name = fields.Char(string="Question", required=True, translate=True)
    placeholder = fields.Char(string="Placeholder", translate=True)
    question_required = fields.Boolean(string="Mandatory", default=False)
    question_type = fields.Selection(
        QUESTION_TYPE_SELECTION,
        string="Answer Type",
        required=True,
        default="char",
    )
    answer_ids = fields.One2many(
        "appointment.answer",
        "question_id",
        string="Answers",
        copy=True,
    )
    answer_input_ids = fields.One2many(
        "appointment.answer.input",
        "question_id",
        string="Submitted Answers",
    )
    extra_comment = fields.Html(string="Extra Comment", translate=True)

    _check_default_is_reusable = models.Constraint(
        "CHECK(NOT is_default OR is_reusable)",
        "A default question must also be marked as reusable.",
    )

    @api.depends("appointment_type_ids")
    def _compute_appointment_count(self):
        for question in self:
            question.appointment_count = len(question.appointment_type_ids)

    @api.constrains("question_type", "answer_ids")
    def _check_choice_question_answers(self):
        for question in self:
            if (
                question.question_type in ("select", "radio", "checkbox")
                and not question.answer_ids
            ):
                raise ValidationError(
                    _(
                        'Choice question "%(name)s" requires at least one predefined answer.',
                        name=question.name,
                    )
                )

    def action_view_question_answer_inputs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "appointment.appointment_answer_input_action"
        )
        action["domain"] = [("question_id", "=", self.id)]
        action["context"] = {"default_question_id": self.id}
        return action

    def action_view_appointment_types(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Appointment Types"),
            "res_model": "appointment.type",
            "view_mode": "kanban,list,form",
            "views": [[False, "kanban"], [False, "list"], [False, "form"]],
            "domain": [("id", "in", self.appointment_type_ids.ids)],
        }


class AppointmentAnswer(models.Model):
    _name = "appointment.answer"
    _description = "Appointment Predefined Answer"
    _order = "sequence, id"

    question_id = fields.Many2one(
        "appointment.question",
        string="Question",
        required=True,
        ondelete="cascade",
    )
    name = fields.Char(string="Answer", required=True, translate=True)
    sequence = fields.Integer(string="Sequence", default=10)


class AppointmentAnswerInput(models.Model):
    _name = "appointment.answer.input"
    _description = "Appointment Answer Input"
    _order = "id desc"

    question_id = fields.Many2one(
        "appointment.question",
        string="Question",
        required=True,
        ondelete="restrict",
    )
    value_answer_id = fields.Many2one(
        "appointment.answer",
        string="Selected Answer",
        ondelete="restrict",
    )
    value_text_box = fields.Text(string="Text Answer")
    appointment_type_id = fields.Many2one(
        "appointment.type",
        string="Appointment Type",
        required=True,
        ondelete="cascade",
    )
    calendar_event_id = fields.Many2one(
        "calendar.event",
        string="Booking Meeting",
        required=True,
        index=True,
        ondelete="cascade",
    )
    partner_id = fields.Many2one("res.partner", string="Customer")
    question_type = fields.Selection(
        related="question_id.question_type",
        string="Type",
        readonly=True,
    )

    _check_answer_value_present = models.Constraint(
        "CHECK(value_answer_id IS NOT NULL OR COALESCE(BTRIM(value_text_box), '') != '')",
        "An answer input must contain either a selected option or non-empty text.",
    )
