# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Repair features for Quality Control",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Quality",
    "summary": "Quality control points, inspection checks, alerts, and gates for Repairs",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "repair",
        "quality_control",
    ],
    "data": [
        "views/quality_repair_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
