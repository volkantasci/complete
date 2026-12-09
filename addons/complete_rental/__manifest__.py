# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Rental Management",
    "summary": "Product & equipment rental orders, tiered pricing, availability, and invoicing",
    "version": "20.0.1.0.0",
    "category": "Sales/Rental",
    "author": "Complete",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mail", "product", "account"],
    "data": [
        "security/rental_security.xml",
        "security/ir.access.csv",
        "data/rental_data.xml",
        "views/rental_views.xml",
    ],
    "installable": True,
    "application": False,
}
