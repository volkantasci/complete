# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents Website",
    "summary": "Associate documents with websites so shared links use the chosen website domain",
    "description": (
        "Extends Documents with a company-scoped Website field used to derive share URLs, "
        "optional inline editing in the multi-website list view, and top-window navigation "
        "escaping for portal document routes inside the Website editor preview."
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "documents",
        "website",
    ],
    "data": [
        "views/documents_website_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "website_documents/static/src/xml/documents_website.xml",
            "website_documents/static/src/js/documents_website.js",
        ],
    },
    "installable": True,
    "auto_install": True,
}
