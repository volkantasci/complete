# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "PLM integration for Work Order Instructions",
    "version": "20.0.1.0.0",
    "category": "Manufacturing/Product Lifecycle Management (PLM)",
    "summary": "ECO routing instruction diffs and Shop Floor draft revision proposals",
    "description": (
        "Extends engineering change orders to compute added, removed, and test-type-changed "
        "work-order instruction rows, clones baseline operation steps into manufacturing-order "
        "revision BoMs, and routes Shop Floor step additions and change proposals directly into "
        "an open ECO draft revision."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "mrp_workorder",
        "mrp_plm",
    ],
    "data": [],
    "installable": True,
    "auto_install": True,
    "application": False,
}
