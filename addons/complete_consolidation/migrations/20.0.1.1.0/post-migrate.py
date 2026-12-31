# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Drop the legacy inactive Audit Reports menu replaced by the Consolidation submenu."""


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        "SELECT res_id FROM ir_model_data "
        "WHERE module = %s AND name = %s AND model = %s",
        ('complete_consolidation', 'account_reports_audit_reports_menu', 'ir.ui.menu'),
    )
    row = cr.fetchone()
    if row:
        # Children were re-parented to the Consolidation submenu by the data load.
        cr.execute(
            "UPDATE ir_ui_menu SET parent_id = NULL "
            "WHERE parent_id = %s",
            (row[0],),
        )
        cr.execute('DELETE FROM ir_ui_menu WHERE id = %s', (row[0],))
    cr.execute(
        "DELETE FROM ir_model_data "
        "WHERE module = %s AND name = %s AND model = %s",
        ('complete_consolidation', 'account_reports_audit_reports_menu', 'ir.ui.menu'),
    )
