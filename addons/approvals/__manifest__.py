# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Approvals",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Approvals",
    "sequence": 255,
    "summary": "Configurable internal approval workflows with parallel sign-off",
    "description": (
        "Clean-room AGPL-3 Approvals application providing a category dashboard, "
        "dynamic per-category request fields and product lines, automated numbering, "
        "parallel multi-approver thresholds with optional manager sign-off, officer "
        "force-approval overrides, document preview with post-decision attachment "
        "locks, inline chatter and activity-popover decisions, and PDF summaries."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "mail",
        "hr",
        "product",
    ],
    "data": [
        "security/approvals_security.xml",
        "security/ir.access.csv",
        "data/approvals_mail_data.xml",
        "data/approvals_category_data.xml",
        "report/approval_request_report.xml",
        "views/approval_category_views.xml",
        "views/approval_request_views.xml",
        "views/approval_product_line_views.xml",
        "views/approvals_menus.xml",
    ],
    "demo": [
        "demo/approvals_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "approvals/static/src/scss/approvals.scss",
            "approvals/static/src/core/approval_approver_model.js",
            "approvals/static/src/components/approval_activity_actions.js",
            "approvals/static/src/components/approval_activity_actions.xml",
            "approvals/static/src/components/approval_attach_widget.js",
            "approvals/static/src/components/approval_attach_widget.xml",
            "approvals/static/src/patches/activity_patch.js",
            "approvals/static/src/patches/activity_patch.xml",
            "approvals/static/src/views/category_kanban_view.js",
            "approvals/static/src/views/category_kanban_view.xml",
        ],
        "web.assets_web_dark": [
            "approvals/static/src/scss/approvals.dark.scss",
        ],
    },
    "application": True,
    "installable": True,
}
