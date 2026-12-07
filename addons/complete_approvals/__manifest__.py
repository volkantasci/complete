# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Approvals",
    "summary": "Configurable parallel and sequential approval workflows for teams",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Approvals",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["base", "mail", "hr"],
    "data": [
        "security/approvals_security.xml",
        "security/ir.access.csv",
        "data/approvals_data.xml",
        "views/approvals_views.xml",
    ],
    "installable": True,
    "application": False,
}
