# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Document OCR Core",
    "summary": (
        "Shared OCR digitization jobs, webhook receiver, polling cron, and record mixin "
        "powered by Complete AI Gateway"
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/AI",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["complete_ai_gateway", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_cron_data.xml",
        "views/ocr_job_views.xml",
    ],
    "installable": True,
    "application": False,
}
