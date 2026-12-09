# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Data Cleaning & Recycle",
    "summary": "Detect duplicates, normalize fields, and automate archive/recycle retention rules",
    "version": "20.0.1.0.0",
    "category": "Productivity/Data Cleaning",
    "sequence": 148,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "base",
        "mail",
        "web",
    ],
    "data": [
        "security/ir.access.csv",
        "data/recycle_cron.xml",
        "views/data_recycle_views.xml",
    ],
    "installable": True,
    "application": False,
}
