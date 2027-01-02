# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Transient wizard that generates an AI field for one or several records."""

from __future__ import annotations

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteAiFieldWizard(models.TransientModel):
    _name = "complete.ai.field.wizard"
    _description = "Generate AI Field"

    config_id = fields.Many2one(
        "complete.ai.field", string="AI Field", required=True, ondelete="cascade"
    )
    res_model = fields.Char(string="Record Model", required=True)
    res_id = fields.Integer(string="Record ID")
    record_ids_text = fields.Char(
        string="Records", help="Comma separated record ids when generating for several records."
    )
    overwrite = fields.Boolean(
        string="Overwrite Existing Values",
        default=False,
        help="Replace values already stored in the target field.",
    )
    record_info = fields.Char(string="Selected Records", compute="_compute_record_info")
    current_value = fields.Text(string="Current Value", compute="_compute_current_value")
    result_message = fields.Text(string="Result", readonly=True)
    state = fields.Selection(
        [("draft", "Ready"), ("done", "Done"), ("error", "Error")],
        default="draft",
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("res_model") and vals.get("config_id"):
                vals["res_model"] = (
                    self.env["complete.ai.field"].browse(vals["config_id"]).model_name
                )
        return super().create(vals_list)

    def _record_ids(self) -> list[int]:
        self.ensure_one()
        ids: list[int] = []
        if self.record_ids_text:
            for token in str(self.record_ids_text).replace(" ", ",").split(","):
                if token.isdigit():
                    ids.append(int(token))
        if self.res_id and self.res_id not in ids:
            ids.insert(0, self.res_id)
        seen = set()
        ordered = []
        for record_id in ids:
            if record_id not in seen:
                seen.add(record_id)
                ordered.append(record_id)
        return ordered

    def _records(self):
        self.ensure_one()
        if not self.res_model or self.res_model not in self.env:
            return self.env["complete.ai.field"]
        return self.env[self.res_model].sudo().browse(self._record_ids()).exists()

    @api.depends("config_id", "res_id", "record_ids_text")
    def _compute_record_info(self):
        for wizard in self:
            records = wizard._records()
            wizard.record_info = records.mapped("display_name")[:5] if records else ""

    @api.depends("config_id", "res_id", "record_ids_text")
    def _compute_current_value(self):
        for wizard in self:
            records = wizard._records()
            if (
                len(records) == 1
                and wizard.config_id
                and wizard.config_id.field_name in records._fields
            ):
                wizard.current_value = str(records[wizard.config_id.field_name] or "")
            else:
                wizard.current_value = ""

    def action_generate(self):
        """Run the configured generation for the selected records."""
        self.ensure_one()
        if not self.config_id:
            raise UserError(_("Select an AI field configuration."))
        records = self._records()
        if not records:
            raise UserError(_("Select at least one record."))
        if len(records) > 500:
            raise UserError(_("Select at most 500 records per batch."))
        summary = self.config_id._generate_for_records(
            records, confirm_overwrite=bool(self.overwrite)
        )
        self.result_message = _(
            "Processed: %(processed)s, updated: %(updated)s, skipped: %(skipped)s, "
            "errors: %(errors)s",
            processed=summary["processed"],
            updated=summary["updated"],
            skipped=summary["skipped"],
            errors=len(summary["errors"]),
        )
        if summary["errors"]:
            details = "\n".join(
                f"Record {e['id']}: {e['message']}"
                for e in summary["errors"][:20]
            )
            self.result_message = f"{self.result_message}\n{details}"
        self.state = "error" if summary["errors"] and not summary["updated"] else "done"
        return {
            "type": "ir.actions.act_window",
            "name": _("Generate AI Field"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }
