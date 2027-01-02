# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Sign",
    "summary": "Request electronic signatures for any website document from a public form",
    "description": (
        "Auto-installed bridge (website, sign) that adds a public 'Request a signature' "
        "page and form: an anonymous visitor selects a published signature template, "
        "provides name/email, and Odoo creates a one-time sign.request and opens the "
        "existing public signer flow."
    ),
    "version": "20.0.1.0.0",
    "category": "Sales/Sign",
    "sequence": 106,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["website", "sign"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/website_sign_templates.xml",
        "views/res_config_settings_views.xml",
        "data/website_sign_data.xml",
    ],
    "installable": True,
    "application": False,
}
