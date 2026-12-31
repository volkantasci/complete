# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "UTM Deduplication",
    "summary": "Enable Data Cleaning deduplication for UTM sources, mediums and campaigns",
    "version": "20.0.1.0.0",
    "category": "Productivity/Data Cleaning",
    "sequence": 138,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["data_merge", "utm"],
    "auto_install": True,
    "post_init_hook": "_seed_deduplication_rules",
    "installable": True,
    "application": False,
}
