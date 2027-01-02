# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Appointment CRM",
    "summary": "Carry website and UTM context from website appointments into CRM opportunities",
    "version": "20.0.1.0.0",
    "category": "Services/Appointment",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["website_appointment", "appointment_crm"],
    "data": [
        "views/appointment_type_views.xml",
        "views/crm_lead_views.xml",
    ],
    "auto_install": ["website_appointment", "appointment_crm"],
    "installable": True,
    "application": False,
}
