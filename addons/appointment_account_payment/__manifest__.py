# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appointment Account Payment",
    "summary": "Require an up-front payment before confirming an appointment booking",
    "version": "20.0.1.0.0",
    "category": "Services/Appointment",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["appointment", "account_payment"],
    "data": [
        "data/product_data.xml",
        "data/ir_cron_data.xml",
        "views/appointment_type_views.xml",
        "views/calendar_event_views.xml",
        "views/appointment_templates_payment.xml",
    ],
    "auto_install": ["appointment", "account_payment"],
    "installable": True,
    "application": False,
}
