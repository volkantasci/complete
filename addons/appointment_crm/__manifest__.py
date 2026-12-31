# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appointment CRM",
    "summary": "Create CRM opportunities from scheduled appointments",
    "version": "20.0.1.0.0",
    "category": "Services/Appointment",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["appointment", "crm"],
    "data": [
        "views/appointment_type_views.xml",
        "views/crm_lead_views.xml",
    ],
    "auto_install": True,
    "installable": True,
    "application": False,
}
