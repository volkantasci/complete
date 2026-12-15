# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

USER_RELATION = "planning_vehicle_warehouse_user_rel"


class PlanningVehicleWarehouse(models.Model):  # vehicle mapping
    _name = "planning.vehicle.warehouse"
    _description = "Vehicle Warehouse Mapping"
    _rec_name = "warehouse_id"
    _check_company_auto = True
    _order = "id asc"

    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse (Vehicle)",
        required=True,
        check_company=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="warehouse_id.company_id",
        store=True,
        readonly=True,
    )
    user_ids = fields.Many2many(
        "res.users",
        relation=USER_RELATION,
        column1="vehicle_warehouse_id",
        column2="user_id",
        string="Assigned to",
    )

    _warehouse_unique = models.Constraint(
        "unique(warehouse_id)",
        "This warehouse is already mapped to a vehicle warehouse record.",
    )

    @api.constrains("warehouse_id")
    def _check_warehouse_unique_message(self):
        for record in self:
            others = self.sudo().search(
                [("warehouse_id", "=", record.warehouse_id.id), ("id", "!=", record.id)]
            )
            if others:
                raise ValidationError(
                    _(
                        "Warehouse %s is already mapped to a vehicle.",
                        record.warehouse_id.display_name,
                    )
                )

    @api.constrains("user_ids", "company_id")
    def _check_unique_user_per_company(self):  # one per user
        for record in self:
            if not record.company_id or not record.user_ids:
                continue
            duplicates = self.sudo().search(
                [
                    ("id", "!=", record.id),
                    ("company_id", "=", record.company_id.id),
                    ("user_ids", "in", record.user_ids.ids),
                ]
            )
            if not duplicates:
                continue
            offenders = (record.user_ids & duplicates.mapped("user_ids")).mapped("name")
            raise ValidationError(
                _(
                    "Each user may only have one assigned vehicle per company. "
                    "Conflicting users: %s.",
                    ", ".join(offenders),
                )
            )

    def _sync_users_warehouse(self, users, warehouse, clear_only=False):
        self.ensure_one()
        company = self.company_id or self.env.company
        for user in users.sudo():
            if clear_only:
                other = self.sudo().search(
                    [
                        ("id", "!=", self.id),
                        ("company_id", "=", company.id),
                        ("user_ids", "in", user.ids),
                    ],
                    limit=1,
                )
                if other and other.warehouse_id:
                    user.with_company(company).property_warehouse_id = other.warehouse_id
                else:
                    user.with_company(company).property_warehouse_id = False
            else:
                user.with_company(company).property_warehouse_id = warehouse

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            warehouse_id = vals.get("warehouse_id")
            if warehouse_id and self.sudo().search_count(
                [("warehouse_id", "=", warehouse_id)], limit=1
            ):
                raise ValidationError(
                    _("This warehouse is already mapped to a vehicle warehouse record.")
                )
        records = super().create(vals_list)
        for record in records:
            if record.user_ids and record.warehouse_id:
                record._sync_users_warehouse(record.user_ids, record.warehouse_id)
        return records

    def write(self, vals):
        old_users = {}
        old_warehouse = {}
        for record in self:
            old_users[record.id] = record.user_ids
            old_warehouse[record.id] = record.warehouse_id
        res = super().write(vals)
        for record in self:
            if "warehouse_id" in vals and old_warehouse.get(record.id) != record.warehouse_id:
                old_wh = old_warehouse.get(record.id)
                if old_wh:
                    for user in record.user_ids:
                        user.with_company(
                            record.company_id
                        ).property_warehouse_id = record.warehouse_id
            if "user_ids" in vals:
                removed = old_users.get(record.id, self.env["res.users"]) - record.user_ids
                if removed:
                    record._sync_users_warehouse(removed, False, clear_only=True)
            if record.user_ids and record.warehouse_id:
                record._sync_users_warehouse(record.user_ids, record.warehouse_id)
        return res

    def unlink_vehicle(self):
        self.unlink()
        return True

    def unlink(self):
        pairs = []
        for record in self:
            company = record.company_id or self.env.company
            for user in record.user_ids:
                pairs.append((user.id, company.id, record.warehouse_id.id))
        res = super().unlink()
        VW = self.sudo()
        for user_id, company_id, warehouse_id in pairs:
            user = self.env["res.users"].sudo().browse(user_id).exists()
            if not user:
                continue
            company = self.env["res.company"].sudo().browse(company_id).exists()
            if not company:
                continue
            user_company = user.with_company(company)
            if user_company.property_warehouse_id.id != warehouse_id:
                continue
            other = VW.search(
                [("company_id", "=", company.id), ("user_ids", "in", user.ids)], limit=1
            )
            user_company.property_warehouse_id = other.warehouse_id if other else False
        return res
