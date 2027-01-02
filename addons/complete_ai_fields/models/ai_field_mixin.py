# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Mixin that adds generation entry points to models with AI fields."""

from __future__ import annotations

from odoo import _, fields, models
from odoo.exceptions import UserError


class CompleteAiFieldMixin(models.AbstractModel):
    _name = "complete.ai.field.mixin"
    _description = "AI Field Mixin"

    complete_ai_field_ids = fields.Many2many(
        "complete.ai.field",
        string="AI Fields",
        compute="_compute_complete_ai_field_ids",
    )

    def _compute_complete_ai_field_ids(self):
        config_model = self.env["complete.ai.field"].sudo()
        for record in self:
            configs = config_model._for_record(record)
            record.complete_ai_field_ids = (
                configs.ids if hasattr(record, "complete_ai_field_ids") else False
            )

    def _get_complete_ai_configs(self, config_id=None):
        configs = self.env["complete.ai.field"].sudo()._for_record(self, config_id=config_id)
        if not configs:
            raise UserError(_("No active AI field configuration applies to this record."))
        return configs

    def action_complete_ai_generate(self, config_id=None):
        """Generate one AI field for the current record (single-record form button)."""
        self.ensure_one()
        config_id = config_id or self.env.context.get("complete_ai_field_id")
        configs = self._get_complete_ai_configs(config_id=config_id)
        if len(configs) != 1:
            raise UserError(_("Select which AI field to generate when several apply."))
        return configs.action_open_generate(self)

    def action_open_complete_ai_field(self, config_id=None):
        """Open the configuration form when the model has no mixin button."""
        config_id = config_id or self.env.context.get("complete_ai_field_id")
        config = (
            self.env["complete.ai.field"].sudo().browse(config_id).exists() if config_id else False
        )
        if not config:
            raise UserError(_("No AI field configuration selected."))
        return {
            "type": "ir.actions.act_window",
            "name": config.name,
            "res_model": "complete.ai.field",
            "res_id": config.id,
            "view_mode": "form",
        }

    def action_complete_ai_generate_all(self):
        """Run every applicable AI field for the selected records."""
        if not self:
            raise UserError(_("Select at least one record."))
        configs = self._get_complete_ai_configs()
        messages = []
        succeeded = True
        for config in configs:
            summary = config._generate_for_records(self)
            if summary["errors"]:
                succeeded = False
            messages.append(
                _(
                    "%(name)s: %(updated)s updated, %(skipped)s skipped, %(errors)s errors",
                    name=config.name,
                    updated=summary["updated"],
                    skipped=summary["skipped"],
                    errors=len(summary["errors"]),
                )
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("AI Fields"),
                "message": "\n".join(messages),
                "type": "success" if succeeded else "warning",
                "sticky": False,
            },
        }

    def action_complete_ai_open_wizard(self, config_id=None):
        """Open the batch wizard for the selected records and one configuration."""
        configs = self._get_complete_ai_configs(config_id=config_id)
        if len(configs) != 1:
            raise UserError(_("Select which AI field to generate when several apply."))
        return configs.action_open_run_wizard()
