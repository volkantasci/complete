# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Generic "Transcribe audio" entry point for every mail.thread record."""

from __future__ import annotations

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError


class MailThreadTranscription(models.AbstractModel):
    _inherit = "mail.thread"

    @api.model
    def _transcription_text_fields(self, record):
        """Return writable text/html fields that make sense as transcript destinations."""
        result = []
        for name, field in record._fields.items():
            if field.type in ("text", "html") and not field.readonly and not field.compute:
                if name.startswith(("x_", "message_", "activity_")):
                    continue
                result.append(name)
        return result

    def action_open_ai_transcription(self):
        """Open the AI transcription wizard bound to this record/chatter."""
        self.ensure_one()
        if not self.env.user.has_group("base.group_user"):
            raise AccessError(_("Only internal users can use AI transcription."))
        try:
            self.check_access("write")
        except AccessError as exc:
            raise UserError(
                _("You need write access on this record to insert a transcript.")
            ) from exc
        text_fields = self._transcription_text_fields(self)
        default_field = text_fields[0] if text_fields else ""
        return {
            "type": "ir.actions.act_window",
            "name": _("Transcribe Audio"),
            "res_model": "complete.ai.transcription.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_record_display_name": self.display_name,
                "default_target_field_name": default_field,
                "default_insert_target": "chatter" if hasattr(self, "message_post") else "field",
                "active_model": self._name,
                "active_id": self.id,
            },
        }
