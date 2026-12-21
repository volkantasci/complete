# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Import QIF Bank Statement",
    "summary": "Import Quicken QIF bank statements with journal date and decimal settings",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_statement_import_file"],
    "data": ["views/account_journal_views.xml"],
    "installable": True,
    "application": False,
}
