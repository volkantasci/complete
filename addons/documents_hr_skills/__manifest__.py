# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Certificates",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Maintain employee Certificate folders and archive skill/resume certificates.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "documents_hr", "hr_skills"],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_post_init_hook",
}
