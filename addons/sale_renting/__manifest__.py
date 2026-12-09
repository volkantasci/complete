# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Rental",
    "version": "20.0.1.0.0",
    "category": "Sales/Sales",
    "sequence": 160,
    "summary": "Schedule equipment rentals, manage pickups and returns, and price by duration",
    "description": (
        "Clean-room Rental application adding periodicity configuration on products, "
        "interval-aware pricelist multiplication, rental period scheduling on sales orders, "
        "pickup and return handover wizards, an interactive six-card KPI dashboard, a Gantt "
        "rental schedule, pickup receipts, customer portal dates, and daily-prorated analytics."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "sale",
        "web_gantt",
    ],
    "data": [
        "security/ir.access.csv",
        "report/rental_receipt_templates.xml",
        "report/rental_reports.xml",
        "report/sale_order_report_inherit.xml",
        "views/sale_portal_inherit.xml",
        "wizard/rental_order_wizard_views.xml",
        "views/product_pricelist_item_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
        "views/sale_rental_schedule_views.xml",
        "views/sale_rental_report_views.xml",
        "views/res_config_settings_views.xml",
        "views/rental_menus.xml",
    ],
    "demo": [
        "demo/rental_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sale_renting/static/src/dashboard/rental_dashboard.scss",
            "sale_renting/static/src/dashboard/rental_dashboard.xml",
            "sale_renting/static/src/dashboard/rental_dashboard.js",
            "sale_renting/static/src/views/rental_dashboard_views.xml",
            "sale_renting/static/src/views/rental_dashboard_views.js",
            "sale_renting/static/src/views/schedule_gantt_view.js",
            "sale_renting/static/src/patches/rental_line_patches.js",
            "sale_renting/static/src/scss/rental_backend.scss",
        ],
        "web.assets_web_dark": [
            "sale_renting/static/src/dashboard/rental_dashboard.dark.scss",
        ],
    },
    "application": True,
    "installable": True,
}
