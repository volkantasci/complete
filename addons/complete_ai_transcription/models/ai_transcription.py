# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Persistent audio transcription jobs backed by complete.ai.gateway.transcribe."""

from __future__ import annotations

import base64

from odoo import _, api, fields, models
from odoo.exceptions import UserError

MAX_AUDIO_BYTES = 20 * 1024 * 1024  # conservative OpenAI-compatible Whisper upload ceiling
ALLOWED_MIME_TYPES = (
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/wav",
    "audio/x-wav",
    "audio/ogg",
    "audio/webm",
    "audio/flac",
    "audio/aac",
)
ALLOWED_EXTENSIONS = (
    ".mp3",
    ".mpga",
    ".mpeg",
    ".m4a",
    ".mp4",
    ".wav",
    ".ogg",
    ".webm",
    ".flac",
    ".aac",
)


def guess_audio_mimetype(filename: str | None, fallback: str | None = None) -> str:
    """Return an audio MIME type for an uploaded file name, else the fallback."""
    name = (filename or "").lower()
    if name.endswith(".mp3") or name.endswith(".mpga") or name.endswith(".mpeg"):
        return "audio/mpeg"
    if name.endswith(".m4a") or name.endswith(".mp4"):
        return "audio/mp4"
    if name.endswith(".wav"):
        return "audio/wav"
    if name.endswith(".ogg"):
        return "audio/ogg"
    if name.endswith(".webm"):
        return "audio/webm"
    if name.endswith(".flac"):
        return "audio/flac"
    if name.endswith(".aac"):
        return "audio/aac"
    return (fallback or "audio/mpeg").split(";")[0].strip() or "audio/mpeg"


def to_raw_bytes(value) -> bytes:
    """Normalize Odoo 20 Binary field values (bytes, BinaryValue, base64 str) to raw bytes."""
    if value is None:
        return b""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if hasattr(value, "content"):
        return bytes(value.content)
    if hasattr(value, "open"):
        with value.open() as handle:
            return handle.read()
    if isinstance(value, str):
        return base64.b64decode(value)
    return bytes(value)


class CompleteAiTranscription(models.Model):
    _name = "complete.ai.transcription"
    _description = "AI Audio Transcription"
    _order = "id desc"

    name = fields.Char(string="Subject", required=True, default="Audio Transcription")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Requested By",
        default=lambda self: self.env.user,
        index=True,
    )
    attachment_id = fields.Many2one(
        "ir.attachment",
        string="Audio File",
        ondelete="set null",
        help="The uploaded audio file. Kept only for the lifetime of the job.",
    )
    audio_filename = fields.Char(string="Audio File Name")
    mimetype = fields.Char(string="Audio MIME Type", default="audio/mpeg")
    audio_size = fields.Integer(string="Audio Size (bytes)")
    language = fields.Char(
        string="Language",
        help="Optional ISO language hint passed to the gateway (e.g. tr, en).",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("done", "Transcribed"),
            ("error", "Error"),
        ],
        string="Status",
        default="draft",
        readonly=True,
        required=True,
    )
    transcript = fields.Text(string="Transcript", readonly=True)
    error_message = fields.Text(string="Error Message", readonly=True)
    transcribed_at = fields.Datetime(string="Transcribed At", readonly=True)
    target_model = fields.Char(string="Target Model")
    target_res_id = fields.Integer(string="Target Record ID")
    target_field = fields.Char(string="Target Field")

    @api.model
    def _validate_audio(self, raw: bytes, mimetype: str, filename: str | None = None) -> None:
        if not raw:
            raise UserError(_("The audio file is empty."))
        if len(raw) > MAX_AUDIO_BYTES:
            raise UserError(
                _(
                    "The audio file is too large (%(size)s MB); the maximum is %(max)s MB.",
                    size=round(len(raw) / (1024 * 1024), 1),
                    max=MAX_AUDIO_BYTES // (1024 * 1024),
                )
            )
        normalized = (mimetype or "").split(";")[0].strip().lower()
        name = (filename or "").lower()
        if name and "." in name and not name.endswith(ALLOWED_EXTENSIONS):
            raise UserError(
                _(
                    "Unsupported audio file type: %s. Upload an audio file such as "
                    "MP3, M4A, WAV, OGG or WEBM.",
                    filename,
                )
            )
        if normalized and not normalized.startswith("audio/"):
            raise UserError(
                _(
                    "Unsupported audio MIME type: %s. Upload MP3, M4A, WAV, OGG or WEBM audio.",
                    mimetype,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(vals_list)

    def _run_transcription(self) -> str:
        """Call the gateway for every job with an audio attachment and store text."""
        gateway = self.env["complete.ai.gateway"]
        for job in self:
            if job.company_id != self.env.company and not self.env.is_superuser():
                raise UserError(_("You cannot transcribe audio for another company."))
            if not job.attachment_id:
                raise UserError(_("No audio file is attached to this transcription."))
            raw = to_raw_bytes(job.attachment_id.sudo().raw)
            mimetype = job.mimetype or guess_audio_mimetype(job.audio_filename)
            try:
                job._validate_audio(raw, mimetype)
            except UserError as exc:
                job.write({"state": "error", "error_message": str(exc)})
                raise
            job.write(
                {
                    "audio_size": len(raw),
                    "audio_filename": job.audio_filename or job.attachment_id.name,
                    "mimetype": mimetype,
                }
            )
            try:
                result = gateway.transcribe(
                    base64.b64encode(raw).decode("ascii"),
                    mimetype=mimetype,
                    language=(job.language or "").strip() or None,
                    res_model=job.target_model or job._name,
                    res_id=job.target_res_id or job.id,
                )
            except UserError as exc:
                job.write({"state": "error", "error_message": str(exc)})
                raise
            text = (result.get("text") or "").strip()
            if not text:
                message = _("The AI Gateway returned an empty transcript.")
                job.write({"state": "error", "error_message": message})
                raise UserError(message)
            job.write(
                {
                    "transcript": text,
                    "state": "done",
                    "error_message": False,
                    "transcribed_at": fields.Datetime.now(),
                }
            )
        return self[:1].transcript if self else ""

    def action_transcribe(self):
        """Run the transcription for this job (explicit button/API entry point)."""
        self.ensure_one()
        self._run_transcription()
        return True

    def action_retry(self):
        self.ensure_one()
        self.write({"state": "draft", "error_message": False})
        return self.action_transcribe()

    @api.model
    def _create_job_from_audio(self, filename: str, raw: bytes, mimetype: str, *,
                               language: str | None = None, target_model: str | None = None,
                               target_res_id: int | None = None, target_field: str | None = None,
                               name: str | None = None):
        """Validate an uploaded audio payload, attach it and create a draft job."""
        guessed = guess_audio_mimetype(filename, mimetype)
        # Explicit MIME types (e.g. "text/plain") are rejected; empty falls back to audio/mpeg.
        explicit = (mimetype or "").split(";")[0].strip().lower()
        check_mimetype = explicit if explicit and not explicit.startswith("audio/") else guessed
        self._validate_audio(raw, check_mimetype, filename)
        self.env["ir.attachment"].check_access("create")
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename or "audio.mp3",
                "raw": raw,
                "mimetype": guessed,
                "type": "binary",
                "res_model": "complete.ai.transcription",
            }
        )
        job = self.create(
            {
                "name": name or filename or "Audio Transcription",
                "attachment_id": attachment.id,
                "audio_filename": filename or attachment.name,
                "mimetype": guessed,
                "audio_size": len(raw),
                "language": (language or "").strip() or False,
                "target_model": target_model or False,
                "target_res_id": target_res_id or 0,
                "target_field": target_field or False,
            }
        )
        attachment.write({"res_id": job.id})
        return job

    def action_open_target(self):
        self.ensure_one()
        if not self.target_model or not self.target_res_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Target Record"),
            "res_model": self.target_model,
            "res_id": self.target_res_id,
            "view_mode": "form",
            "target": "current",
        }
