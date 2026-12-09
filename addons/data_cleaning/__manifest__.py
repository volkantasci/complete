# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Data Cleaning",
    "summary": "Identify and merge duplicate records and standardize field values across models",
    "version": "20.0.1.0.0",
    "category": "Productivity/Data Cleaning",
    "sequence": 135,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["data_recycle", "phone_validation", "mail"],
    "auto_install": ["data_recycle"],
    "data": [
        "security/ir.access.csv",
        "data/mail_templates.xml",
        "data/data_merge_data.xml",
        "data/data_cleaning_data.xml",
        "data/ir_cron_data.xml",
        "views/data_merge_model_views.xml",
        "views/data_merge_record_views.xml",
        "views/data_cleaning_model_views.xml",
        "views/data_cleaning_record_views.xml",
        "views/ir_model_views.xml",
        "views/data_cleaning_menu.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "data_cleaning/static/src/components/merge_details_dialog.scss",
            "data_cleaning/static/src/components/merge_details_dialog.js",
            "data_cleaning/static/src/components/merge_details_dialog.xml",
            "data_cleaning/static/src/views/data_cleaning_list_view.js",
            "data_cleaning/static/src/views/data_merge_list_view.js",
            "data_cleaning/static/src/views/data_merge_list_view.xml",
            "data_cleaning/static/src/cog_menu/data_refresh_cog_menu_patch.js",
        ],
        "web.assets_web_dark": [
            "data_cleaning/static/src/components/merge_details_dialog.dark.scss",
        ],
    },
    "post_init_hook": "_update_default_rules",
    "installable": True,
    "application": False,
}
