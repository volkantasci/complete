# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Transcription wizard: upload/record audio and insert the transcript into a field or chatter."""

from __future__ import annotations

from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.ai_transcription import guess_audio_mimetype, to_raw_bytes


class CompleteAiTranscriptionWizard(models.TransientModel):
    _name = "complete.ai.transcription.wizard"
    _description = "AI Audio Transcription Wizard"

    res_model = fields.Char(string="Record Model", readonly=True)
    res_id = fields.Integer(string="Record ID", readonly=True)
    record_display_name = fields.Char(string="Record", readonly=True)
    audio = fields.Binary(string="Audio File", required=True, attachment=True)
    audio_filename = fields.Char(string="File Name")
    language = fields.Char(
        string="Language",
        help="Optional ISO language hint (e.g. tr, en). Leave empty to auto-detect.",
    )
    insert_target = fields.Selection(
        selection=[
            ("chatter", "Chatter Note"),
            ("field", "Text Field of the Record"),
            ("transcript", "Keep in the Transcription Job"),
        ],
        string="Insert Transcript Into",
        default="chatter",
        required=True,
    )
    target_field_name = fields.Char(
        string="Target Text Field",
        help="Technical name of a Text/Html field on the target record (e.g. description, note).",
    )
    transcript = fields.Text(string="Transcript", readonly=True)
    job_id = fields.Many2one("complete.ai.transcription", string="Transcription Job", readonly=True)
    state = fields.Selection(
        selection=[("new", "New"), ("done", "Transcribed")],
        default="new",
        readonly=True,
    )
    error_message = fields.Text(string="Error", readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")
        if active_model and active_id and active_model in self.env:
            record = self.env[active_model].browse(active_id).exists()
            if record:
                res.setdefault("res_model", active_model)
                res.setdefault("res_id", active_id)
                res.setdefault("record_display_name", record.display_name)
                res.setdefault("target_field_name", self._guess_target_field(record))
        return res

    @api.model
    def _guess_target_field(self, record) -> str:
        for name in ("description", "note", "internal_note", "comment"):
            field = record._fields.get(name)
            if field and field.type in ("text", "html") and not field.readonly:
                return name
        return ""

    def _get_target_record(self):
        self.ensure_one()
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return self.env["complete.ai.transcription"]
        record = self.env[self.res_model].browse(self.res_id).exists()
        if record:
            record.check_access("read")
            record.check_access("write")
        return record

    def action_transcribe(self):
        """Send the uploaded audio to the gateway and store the transcript on the wizard."""
        self.ensure_one()
        audio_value = self.audio
        if not audio_value:
            raise UserError(_("Please upload or record an audio file first."))
        raw = to_raw_bytes(audio_value)
        filename = self.audio_filename or "recording.mp3"
        mimetype = guess_audio_mimetype(filename)
        target = self._get_target_record()
        job = self.env["complete.ai.transcription"]._create_job_from_audio(
            filename,
            raw,
            mimetype,
            language=self.language,
            target_model=target._name if target else None,
            target_res_id=target.id if target else None,
            target_field=self.target_field_name or None,
            name=_("Transcription: %s", filename),
        )
        # Link the wizard to its job before calling the gateway so a gateway
        # failure still leaves the job_id visible on the wizard.
        self.write({"job_id": job.id})
        try:
            job._run_transcription()
        except UserError as exc:
            self.write({"error_message": str(exc), "state": "new"})
            raise
        self.write(
            {
                "transcript": job.transcript,
                "job_id": job.id,
                "state": "done",
                "error_message": False,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": _("Audio Transcription"),
        }

    def action_insert(self):
        """Insert the transcript into the chosen destination (chatter note or text field)."""
        self.ensure_one()
        text = (self.transcript or "").strip()
        if not text:
            raise UserError(_("There is no transcript to insert yet."))
        if self.state != "done":
            raise UserError(_("Transcribe the audio before inserting the transcript."))
        target = self._get_target_record()
        if not target:
            raise UserError(_("The target record no longer exists."))
        if self.insert_target == "transcript":
            return True
        if self.insert_target == "chatter":
            if "message_post" not in dir(target):
                raise UserError(
                    _("The target record does not support chatter; choose a text field instead.")
                )
            body = Markup("<p><strong>%s</strong></p>") % escape(_("Audio Transcription"))
            body += Markup("<p>%s</p>") % escape(text).replace("\n", Markup("<br/>"))
            target.message_post(body=body, subtype_xmlid="mail.mt_note")
            return True
        field_name = (self.target_field_name or "").strip()
        field = target._fields.get(field_name)
        if not field or field.type not in ("text", "html", "char"):
            raise UserError(
                _(
                    "Field %s is not a writable text field on %s.",
                    field_name or "(empty)",
                    target._name,
                )
            )
        if field.type == "html":
            paragraphs = "".join(
                f"<p>{escape(part)}</p>" for part in text.split("\n") if part.strip()
            )
            existing_html = target[field_name] or ""
            target.write({field_name: f"{existing_html}{paragraphs}"})
        elif field.type == "char":
            target.write({field_name: text[: field.size or len(text)]})
        else:
            existing = target[field_name] or ""
            separator = "\n\n" if existing.strip() else ""
            target.write({field_name: f"{existing}{separator}{text}"})
        if self.job_id:
            self.job_id.write({"target_field": field_name})
        return True

    def action_open_job(self):
        self.ensure_one()
        if not self.job_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Transcription Job"),
            "res_model": "complete.ai.transcription",
            "res_id": self.job_id.id,
            "view_mode": "form",
            "target": "current",
        }
