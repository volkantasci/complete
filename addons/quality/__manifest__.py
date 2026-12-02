# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Quality Base",
    "summary": "Core quality control points, inspections, alerts, and team models",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Quality",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock"],
    "data": [
        "security/quality_security.xml",
        "security/ir.access.csv",
        "data/quality_data.xml",
    ],
    "installable": True,
    "application": False,
}
