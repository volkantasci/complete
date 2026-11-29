# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import hashlib

from odoo import Command, api, fields, models


def compute_binary_sha256(binary_value) -> str:
    """Return lowercase hex SHA-256 digest for an Odoo Binary field value."""
    if not binary_value:
        return ""
    if hasattr(binary_value, "content"):
        raw = binary_value.content or b""
    elif isinstance(binary_value, bytes):
        try:
            raw = base64.b64decode(binary_value, validate=True)
        except Exception:
            raw = binary_value
    elif isinstance(binary_value, str):
        raw = base64.b64decode(binary_value.encode("ascii"))
    else:
        raw = bytes(binary_value)
    return hashlib.sha256(raw).hexdigest()


class CompleteSignRole(models.Model):
    _name = "complete.sign.role"
    _description = "Signature Participant Role"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(default=0)
    active = fields.Boolean(default=True)


class CompleteSignTemplate(models.Model):
    _name = "complete.sign.template"
    _description = "Electronic Signature Template"
    _order = "name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    routing_mode = fields.Selection(
        selection=[
            ("parallel", "Parallel (All Signers Together)"),
            ("sequential", "Sequential (Ordered by Step)"),
        ],
        default="sequential",
        required=True,
    )
    validity_days = fields.Integer(default=14, string="Default Validity (Days)")
    instructions = fields.Text(translate=True)
    document_data = fields.Binary(string="Template Document", attachment=True)
    document_filename = fields.Char(string="Document Filename")
    document_sha256 = fields.Char(
        string="Source SHA-256",
        compute="_compute_document_sha256",
        store=True,
        readonly=True,
    )
    slot_ids = fields.One2many(
        comodel_name="complete.sign.template.slot",
        inverse_name="template_id",
        string="Signature Fields",
    )

    @api.depends("document_data")
    def _compute_document_sha256(self):
        for tmpl in self:
            tmpl.document_sha256 = compute_binary_sha256(tmpl.document_data)

    def action_spawn_request(self):
        self.ensure_one()
        distinct_roles = self.slot_ids.mapped("role_id")
        signer_cmds = [
            Command.create({"sequence": (idx + 1) * 10, "role_id": role.id})
            for idx, role in enumerate(distinct_roles)
        ]
        req = self.env["complete.sign.request"].create(
            {
                "subject": self.name,
                "template_id": self.id,
                "company_id": self.company_id.id or self.env.company.id,
                "routing_mode": self.routing_mode,
                "document_data": self.document_data,
                "document_filename": self.document_filename,
                "signer_ids": signer_cmds,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Signature Request"),
            "res_model": "complete.sign.request",
            "res_id": req.id,
            "view_mode": "form",
        }


class CompleteSignTemplateSlot(models.Model):
    _name = "complete.sign.template.slot"
    _description = "Template Signature Field Definition"
    _order = "page_number, sequence, id"

    template_id = fields.Many2one(
        comodel_name="complete.sign.template",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    label = fields.Char(required=True)
    slot_type = fields.Selection(
        selection=[
            ("signature", "Signature"),
            ("initials", "Initials"),
            ("date", "Signing Date"),
            ("text", "Text Entry"),
            ("checkbox", "Acknowledgement Checkbox"),
        ],
        default="signature",
        required=True,
    )
    role_id = fields.Many2one(
        comodel_name="complete.sign.role",
        string="Assigned Role",
        required=True,
    )
    page_number = fields.Integer(default=1)
    is_mandatory = fields.Boolean(default=True)
