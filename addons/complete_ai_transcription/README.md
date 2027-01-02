# Complete AI Transcription (`complete_ai_transcription`)

Speech-to-text for Odoo 20 Community via a self-hosted `odoo-ai-gateway` instance.
Upload or record an audio file, transcribe it with the gateway's
`POST /api/odoo_ai/1/get_transcription` JSON-RPC endpoint, and insert the returned
text into a chatter note, a text field of the target record, or keep it on the
transcription job. AGPL-3.0-only.

## Features

- **Transcribe Audio wizard** (`complete.ai.transcription.wizard`): audio file
  upload (MP3, M4A, WAV, OGG, WebM, FLAC, MP4, AAC), optional ISO language hint,
  transcript preview, and one-click insertion into: Chatter Note (posts an internal
  note `mail.mt_note` to the target record), Text Field of the Record (appends the
  transcript to a writable Text/Html/Char field; HTML fields get escaped `<p>`
  paragraphs), or Keep in the Transcription Job (stores the transcript on the job only).
- **Generic record entry point**: every `mail.thread` record gains the
  `action_open_ai_transcription()` method (and a **Transcribe Audio** header button
  on the contact form / an action-menu entry bound to `res.partner`).
- **Transcription jobs** (`complete.ai.transcription`): persistent audit trail with
  audio attachment, MIME type, size, language, status (`draft`/`done`/`error`),
  transcript, error message, and target model/record/field; retry button on errors.
- **Gateway client extension**: `complete.ai.gateway.transcribe(audio_b64, mimetype=...,
  `language=..., res_model=..., res_id=...)` sends the gateway JSON-RPC request and
  returns `{"text": ..., "raw": ...}`. Odoo never calls OpenRouter/Whisper directly
  and stores no API key.

## Configuration

Install `complete_ai_gateway` and configure its URL in
**Settings → General Settings → Complete AI Gateway**. On the gateway side set
`TRANSCRIPTION_ENABLED=true` and an OpenAI-compatible STT provider (for example
`TRANSCRIPTION_PROVIDER=openrouter`, `TRANSCRIPTION_MODEL=microsoft/mai-transcribe-2`,
`TRANSCRIPTION_API_KEY_FILE=/run/secrets/openrouter_api_key`); see the
`odoo-ai-gateway` README. The gateway answers `{text}` from
`POST /api/odoo_ai/1/get_transcription` with JSON-RPC params
`{"audio": <base64>, "mimetype": <audio/*>, "language": <optional code>}`.

## Usage

1. Open the target record (any `mail.thread` model; e.g. a contact or project task).
2. Click **Transcribe Audio** (header button on contacts, action menu elsewhere, or
   the **AI Gateway → New Transcription** menu for a standalone job).
3. Upload/record an audio file and optionally set a language code; click **Transcribe**.
4. Review the transcript and click **Insert Transcript** to post it to chatter or
   write it into the chosen text field.

## Permissions

All records live in `complete.ai.transcription` (accessible to internal users
`base.group_user`, restricted to the user's companies) and the transient wizard.
Insertion requires write access on the target record; opening the wizard requires an
internal user. Cross-company transcription is rejected.

## Limitations

- **Audio limits**: files above 20 MB are rejected before any network call; only
  `audio/*` extensions/MIME types (MP3, M4A/MP4, WAV, OGG, WebM, FLAC, AAC) are accepted.
- **No real STT in CI**: tests mock the gateway HTTP call (`requests.post`) with the
  documented JSON-RPC response; a live gateway + provider key is required for real audio.
- **Gateway availability**: transcription is enabled only when the gateway has
  `TRANSCRIPTION_ENABLED=true` and a configured STT provider; otherwise the gateway
  returns a JSON-RPC `UnsupportedFeature` error which is stored on the job.
- **Browser recording** depends on the browser's file/audio input (the binary field
  uses a standard file upload widget); no in-browser microphone capture is implemented.
- **No streaming/real-time transcription**; requests are synchronous JSON-RPC writes.
- **Audio storage**: the attachment is kept with the job for audit (transcribe it
  again with Retry); delete the job's attachment if audio must not be retained.
- **`tr.po`** translation is deferred to the next i18n wave.
- **Not built**: meeting summaries, speaker diarization, real-time voice session
  endpoints (`get_realtime_session_token`), Knowledge/HTML editor powerbox integration.
