# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Studio",
    "summary": "No-code custom apps, fields, view extensions, automations, and addon ZIP export",
    "version": "20.0.1.0.0",
    "category": "Technical/Studio",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mail", "base_automation"],
    "data": [
        "security/studio_security.xml",
        "security/ir.access.csv",
        "views/studio_views.xml",
    ],
    "installable": True,
    "application": False,
}
