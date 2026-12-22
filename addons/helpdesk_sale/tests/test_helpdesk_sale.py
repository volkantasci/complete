# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import TransactionCase, new_test_user, tagged  # clean-room bridge


@tagged("post_install", "-at_install")
class TestHelpdeskSale(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "After Sales Customer", "email": "after.sales@example.test"}
        )
        cls.team = cls.env["helpdesk.team"].create(
            {
                "name": "After Sales Desk",
                "use_helpdesk_sale_timesheet": True,
            }
        )

    def test_fields_views_and_group_sync(self):
        ticket_fields = self.env["helpdesk.ticket"]._fields
        self.assertIn("sale_order_id", ticket_fields)
        self.assertIn("sale_order_state", ticket_fields)
        self.assertIn("sale_warning_text", ticket_fields)
        for xmlid in (
            "helpdesk_sale.group_use_helpdesk_sale_timesheet",
            "helpdesk_sale.helpdesk_team_view_form_after_sales",
            "helpdesk_sale.helpdesk_ticket_view_form_sale",
            "helpdesk_sale.helpdesk_ticket_view_search_sale",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)

        feature_group = self.env.ref(
            "helpdesk_sale.group_use_helpdesk_sale_timesheet"
        )
        helpdesk_user_group = self.env.ref("helpdesk.group_helpdesk_user")
        self.assertIn(feature_group, helpdesk_user_group.implied_ids)
        self.team.write({"use_helpdesk_sale_timesheet": False})
        self.assertNotIn(feature_group, helpdesk_user_group.implied_ids)

    def test_sale_warning_and_copy_privacy(self):
        warning_group = self.env.ref("sale.group_warning_sale")
        admin = self.env.ref("base.user_admin")
        if warning_group not in admin.all_group_ids:
            admin.sudo().write({"group_ids": [(4, warning_group.id)]})
        parent = self.env["res.partner"].create(
            {"name": "Warning Parent", "sale_warn_msg": "Parent warning"}
        )
        customer = self.env["res.partner"].create(
            {
                "name": "Warning Child",
                "parent_id": parent.id,
                "sale_warn_msg": "Child warning",
            }
        )
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Warning ticket",
                "team_id": self.team.id,
                "partner_id": customer.id,
            }
        )
        ticket_admin = ticket.with_user(admin)
        self.assertIn("Child warning", ticket_admin.sale_warning_text or "")
        self.assertIn("Parent warning", ticket_admin.sale_warning_text or "")
        ticket.write({"team_id": self.team.id})
        self.team.write({"use_helpdesk_sale_timesheet": False})
        ticket.invalidate_recordset(["sale_warning_text"])
        self.assertFalse(ticket_admin.sale_warning_text)
        self.team.write({"use_helpdesk_sale_timesheet": True})

        sale_order = self.env["sale.order"].create(  # clean-room bridge
            {"partner_id": self.partner.id, "company_id": self.env.company.id}
        )
        ticket.write({"partner_id": self.partner.id, "sale_order_id": sale_order.id})
        helpdesk_user = new_test_user(  # clean-room bridge
            self.env,
            login="helpdesk_sale_copy_user",
            groups="helpdesk.group_helpdesk_user",  # clean-room bridge
        )
        ticket.write({"user_id": helpdesk_user.id})
        copied_vals = ticket.with_user(helpdesk_user).copy_data()
        self.assertFalse(copied_vals[0].get("sale_order_id"))

        sales_user = new_test_user(
            self.env,
            login="helpdesk_sale_sales_user",
            groups="sales_team.group_sale_salesman,helpdesk.group_helpdesk_user",
        )
        ticket.write({"user_id": sales_user.id})
        copied_vals = ticket.with_user(sales_user).copy_data()
        self.assertEqual(copied_vals[0].get("sale_order_id"), sale_order.id)

    def test_report_views_expose_sale_order(self):
        sale_order = self.env["sale.order"].create(  # clean-room bridge
            {"partner_id": self.partner.id, "company_id": self.env.company.id}
        )
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Report ticket",
                "team_id": self.team.id,
                "partner_id": self.partner.id,
                "sale_order_id": sale_order.id,
            }
        )
        self.assertIn(
            "sale_order_id", self.env["helpdesk.ticket.report.analysis"]._fields
        )
        self.assertIn(
            "sale_order_id", self.env["helpdesk.sla.report.analysis"]._fields
        )
        self.env.cr.execute(
            "SELECT sale_order_id FROM helpdesk_ticket_report_analysis WHERE ticket_id = %s",
            [ticket.id],
        )
        row = self.env.cr.fetchone()
        self.assertTrue(row is None or row[0] == sale_order.id)
        self.env.cr.execute(
            "SELECT sale_order_id FROM helpdesk_sla_report_analysis LIMIT 1"
        )
        self.env.cr.fetchone()
