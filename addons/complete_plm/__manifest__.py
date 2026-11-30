# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete PLM",
    "summary": "Engineering Change Orders (ECO) and Bill of Materials revision control",
    "version": "20.0.1.0.0",
    "category": "Manufacturing/Product Lifecycle Management (PLM)",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mrp", "mail"],
    "data": [
        "security/plm_security.xml",
        "security/ir.access.csv",
        "data/plm_data.xml",
        "views/plm_views.xml",
    ],
    "installable": True,
    "application": False,
}
