# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHubDocumentsHrHolidays(TransactionCase):
    def test_leave_attachment_centralizes_and_counts_on_employee(self):
        emp = self.env["hr.employee"].create({"name": "Leave Staff Member E2"})
        work_entry_type = self.env["hr.work.entry.type"].search([], limit=1) or self.env[
            "hr.work.entry.type"
        ].create({"name": "Medical Note Leave E2", "code": "MEDE2"})
        start_day = date.today() + timedelta(days=5)
        leave = self.env["hr.leave"].create(
            {
                "name": "Doctor Appointment",
                "employee_id": emp.id,
                "work_entry_type_id": work_entry_type.id,
                "request_date_from": start_day,
                "request_date_to": start_day,
            }
        )
        base_count = emp._get_document_counts()[emp.id]
        att = self.env["ir.attachment"].create(
            {
                "name": "medical_certificate.pdf",
                "type": "binary",
                "raw": b"%PDF-1.4\n%%EOF\n",
                "mimetype": "application/pdf",
                "res_model": "hr.leave",
                "res_id": leave.id,
            }
        )
        doc = self.env["documents.document"].search([("attachment_id", "=", att.id)], limit=1)
        self.assertTrue(doc)
        self.assertEqual(doc.folder_id, emp.hr_employee_folder_id)
        self.assertEqual((doc.access_internal, doc.access_via_link), ("none", "none"))
        self.assertIn(leave.id, emp._get_linked_records().get("hr.leave", set()))
        self.assertEqual(emp._get_document_counts()[emp.id], base_count + 1)
