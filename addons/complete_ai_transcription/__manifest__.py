# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete AI Transcription",
    "summary": (
        "Upload or record audio and transcribe it to text with the self-hosted "
        "Complete AI Gateway (speech-to-text), then insert the transcript into a "
        "chatter note or a text field of the target record"
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/AI",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["complete_ai_gateway", "mail"],
    "data": [
        "security/ir.access.csv",
        "views/ai_transcription_wizard_views.xml",
        "views/ai_transcription_views.xml",
        "views/res_partner_views.xml",
    ],
    "installable": True,
    "application": False,
}
