# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Electronic Signature",
    "summary": "Electronic document signing with sequential/parallel routing and SHA-256 seals",
    "version": "20.0.1.0.0",
    "category": "Productivity/Sign",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mail"],
    "data": [
        "security/sign_security.xml",
        "security/ir.access.csv",
        "data/sign_data.xml",
        "views/sign_views.xml",
    ],
    "installable": True,
    "application": False,
}
