# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Events Organization Add-on",
    "version": "20.0.1.0.0",
    "category": "Marketing/Events",
    "summary": "Timeline, venue map, and backward attendee cohort views for Events.",
    "description": (
        "Extends Events and Attendees window actions with a venue-grouped Gantt timeline, "
        "a geographic venue map, and a daily backward churn cohort view."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["event", "web_cohort", "web_gantt", "web_map"],
    "data": [
        "views/event_views.xml",
        "views/event_registration_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
}
