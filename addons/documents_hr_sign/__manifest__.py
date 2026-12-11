# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Contract - Signature",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Archive signed employee and contract PDFs directly inside private HR folders",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["documents_hr", "hr_sign", "documents_sign"],
    "data": [
        "data/signature_tag_data.xml",
    ],
    "post_init_hook": "_embed_sign_post_init",
    "installable": True,
    "auto_install": True,
    "application": False,
}
