# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "MRP Subcontracting Enterprise",
    "summary": "Subcontracting portal webclient compatibility bridge",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Manufacturing",
    "sequence": 100,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mrp_subcontracting"],
    "data": [],
    "assets": {
        "mrp_subcontracting.webclient": [
            (
                'before',
                'mrp_subcontracting/static/src/subcontracting_portal/main.js',
                'mrp_subcontracting_enterprise/static/src/js/portal_services_guard.js',
            ),
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
