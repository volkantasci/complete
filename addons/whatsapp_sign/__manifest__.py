# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "WhatsApp-Sign",
    "version": "20.0.1.0.0",
    "category": "WhatsApp",
    "summary": "Deliver signature invitations, completion notices, and refusal alerts via WhatsApp",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["sign", "whatsapp"],
    "data": [
        "data/whatsapp_sign_templates.xml",
        "views/whatsapp_sign_views.xml",
        "report/certificate_whatsapp.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
