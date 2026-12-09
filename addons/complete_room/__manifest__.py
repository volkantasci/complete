# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Meeting Rooms",
    "summary": "Meeting room booking with conflict detection, check-in/release, and calendar sync",
    "version": "20.0.1.0.0",
    "category": "Productivity/Rooms",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mail", "calendar"],
    "data": [
        "security/room_security.xml",
        "security/ir.access.csv",
        "data/room_data.xml",
        "views/room_views.xml",
    ],
    "installable": True,
    "application": False,
}
