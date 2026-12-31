# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appointment Recruitment",
    "summary": "Schedule recruitment interviews with self-service booking links",
    "version": "20.0.1.0.0",
    "category": "Services/Appointment",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["appointment", "hr_recruitment"],
    "data": [
        "data/mail_template_data.xml",
        "views/hr_applicant_views.xml",
        "views/calendar_event_views.xml",
    ],
    "auto_install": True,
    "installable": True,
    "application": False,
}
