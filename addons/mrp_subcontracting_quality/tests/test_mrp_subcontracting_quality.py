# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestMrpSubcontractingQuality(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.team = cls.env["quality.alert.team"].create({"name": "Subcontract QA Team"})
        cls.tt_pf = cls.env.ref("quality.test_type_passfail")
        cls.in_type = cls.env["stock.picking.type"].search(
            [("code", "=", "incoming"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Subcontracted Rotor", "is_storable": True}
        )
        cls.vendor = cls.env["res.partner"].create({"name": "Precision Subcontractor"})
        cls.portal_sub = new_test_user(
            cls.env,
            login="msq_sub_portal",
            groups="base.group_portal",
            partner_id=False,
        )
        cls.portal_sub.partner_id = cls.env["res.partner"].create(
            {"name": "Sub Portal Contact", "email": "sub_portal@example.com"}
        )
        cls.portal_plain = new_test_user(
            cls.env,
            login="msq_plain_portal",
            groups="base.group_portal",
            partner_id=False,
        )
        cls.portal_plain.partner_id = cls.env["res.partner"].create(
            {"name": "Plain Portal Contact", "email": "plain_portal@example.com"}
        )
        # Keep both test users strictly portal-only: in the full co-install some
        # modules extend user defaults, and the bridge's scope guarantee must be
        # tested against a plain portal user.
        portal_group = cls.env.ref("base.group_portal")
        for user in (cls.portal_sub, cls.portal_plain):
            user.write({"group_ids": [Command.set([portal_group.id])]})

    def _picking_with_check(self, partner):
        picking = self.env["stock.picking"].create(
            {
                "partner_id": partner.id,
                "picking_type_id": self.in_type.id,
                "location_id": self.in_type.default_location_src_id.id,
                "location_dest_id": self.in_type.default_location_dest_id.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "picking_id": picking.id,
                "product_id": self.product.id,
                "product_uom_qty": 1.0,
                "uom_id": self.product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
            }
        )
        ml = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": self.product.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "quantity": 1.0,
            }
        )
        check = self.env["quality.check"].create(
            {
                "picking_id": picking.id,
                "move_id": move.id,
                "move_line_id": ml.id,
                "product_id": self.product.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        return picking, move, ml, check

    def _mark_subcontractor(self, partner):
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "subcontract",
                "subcontractor_ids": [Command.set([partner.id])],
            }
        )
        partner.invalidate_recordset(["is_subcontractor"])

    def test_subcontractor_portal_user_unlinks_pending_check_with_scoped_sudo(self):
        picking, _move, ml, check = self._picking_with_check(self.portal_sub.partner_id)
        self.assertTrue(check.exists())
        # Create the subcontracting BoM so the portal contact becomes a subcontractor.
        self._mark_subcontractor(self.portal_sub.partner_id)
        self.assertTrue(self.portal_sub.partner_id.is_subcontractor)

        # Pending check is removed through the bridge's tight sudo elevation.
        self.assertTrue(ml.with_user(self.portal_sub)._unlink_quality_check())
        self.assertFalse(check.exists())
        # The move line itself still exists (only the check was unlinked).
        self.assertTrue(ml.exists())
        # No elevated rights leak: an unrelated pending check on another line
        # stays unreachable to the portal user.
        _p2, _m2, ml2, other_check = self._picking_with_check(self.portal_sub.partner_id)
        self.assertTrue(other_check.exists())
        with self.assertRaises(AccessError):
            other_check.with_user(self.portal_sub).unlink()
        self.assertTrue(other_check.exists())
        # The bridge only elevates the check unlink: deleting the line itself is denied.
        with self.assertRaises(AccessError):
            ml.with_user(self.portal_sub).unlink()

    def test_non_subcontractor_portal_user_is_blocked_with_access_error(self):
        _picking, _move, ml, check = self._picking_with_check(self.portal_plain.partner_id)
        ml_check = ml.with_user(self.portal_plain)._unlink_quality_check
        with self.assertRaises(AccessError):
            ml_check()
        self.assertTrue(check.exists())

    def test_completed_check_is_not_removed_by_unlink(self):
        _picking, _move, ml, check = self._picking_with_check(self.portal_sub.partner_id)
        self._mark_subcontractor(self.portal_sub.partner_id)
        check.do_pass()
        self.assertEqual(check.quality_state, "pass")
        ml.with_user(self.portal_sub)._unlink_quality_check()
        # Only checks in the 'none' state are removed; a passed check stays.
        self.assertTrue(check.exists())
        self.assertEqual(check.quality_state, "pass")
