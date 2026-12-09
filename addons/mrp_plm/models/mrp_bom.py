# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import float_compare


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    version = fields.Integer(string="Version", default=1)
    previous_bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Previous BoM",
        ondelete="set null",
        copy=False,
    )
    active = fields.Boolean(string="Production Ready", default=True)
    image_128 = fields.Image(
        string="Image 128",
        related="product_tmpl_id.image_128",
        readonly=False,
    )
    eco_ids = fields.One2many(
        comodel_name="mrp.eco",
        inverse_name="new_bom_id",
        string="Revision ECOs",
    )
    eco_count = fields.Integer(
        string="# ECOs",
        compute="_compute_eco_count",
    )

    def _get_previous_boms(self):
        """Return self plus every ancestor BoM along previous_bom_id without cycles."""
        self.ensure_one()
        seen_ids = []
        seen_set = set()
        cursor = self.sudo()
        while cursor and cursor.id not in seen_set:
            seen_set.add(cursor.id)
            seen_ids.append(cursor.id)
            cursor = cursor.previous_bom_id
        return self.env["mrp.bom"].with_context(active_test=False).browse(seen_ids)

    def _get_active_version(self):
        """Walk forward along previous_bom_id to find the latest active BoM version."""
        self.ensure_one()
        if self.active:
            return self
        bom_model = self.env["mrp.bom"].with_context(active_test=False)
        target_tmpl = self.product_tmpl_id
        visited = {self.id}
        frontier = [self.id]
        found_active = self.env["mrp.bom"]

        while frontier:
            children = bom_model.search(
                [
                    ("previous_bom_id", "in", frontier),
                    ("product_tmpl_id", "=", target_tmpl.id),
                ],
                order="id desc",
            )
            next_frontier = []
            for child in children:
                if child.id in visited:
                    continue
                visited.add(child.id)
                if child.active:
                    found_active = child
                next_frontier.append(child.id)
            frontier = next_frontier
        return found_active

    def _compute_eco_count(self):
        eco_model = self.env["mrp.eco"]
        for bom in self:
            ancestry_ids = bom._get_previous_boms().ids
            bom.eco_count = eco_model.search_count(
                [
                    "|",
                    ("bom_id", "in", ancestry_ids),
                    ("new_bom_id", "in", ancestry_ids),
                ]
            )

    def apply_new_version(self):
        """Activate revision BoMs and notify sibling ECOs on superseded BoMs of the same product."""
        eco_model = self.env["mrp.eco"].sudo()
        for bom in self:
            bom.with_context(plm_skip_rebase=True).write({"active": True})
            prev_bom = bom.previous_bom_id
            if not prev_bom or prev_bom.product_tmpl_id != bom.product_tmpl_id:
                continue

            sibling_active = eco_model.search(
                [
                    ("bom_id", "=", prev_bom.id),
                    ("new_bom_id", "!=", bom.id),
                    ("state", "in", ("progress", "rebase", "conflict")),
                    ("active", "=", True),
                ]
            )
            if sibling_active:
                sibling_active.write({"current_bom_id": bom.id, "state": "rebase"})

            sibling_confirmed = eco_model.search(
                [
                    ("bom_id", "=", prev_bom.id),
                    ("new_bom_id", "=", False),
                    ("state", "=", "confirmed"),
                    ("active", "=", True),
                ]
            )
            if sibling_confirmed:
                sibling_confirmed.write({"bom_id": bom.id})

            prev_bom.with_context(plm_skip_rebase=True).write({"active": False})
        return True

    def button_mrp_eco(self):
        self.ensure_one()
        ancestry_ids = self._get_previous_boms().ids
        return {
            "name": self.env._("Engineering Change Orders"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.eco",
            "view_mode": "kanban,list,calendar,pivot,graph,form,activity",
            "domain": [
                "|",
                ("bom_id", "in", ancestry_ids),
                ("new_bom_id", "in", ancestry_ids),
            ],
            "context": {
                "default_bom_id": self.id,
                "default_product_tmpl_id": self.product_tmpl_id.id,
            },
            "target": "current",
        }


class MrpBomLine(models.Model):
    _inherit = "mrp.bom.line"

    bom_version = fields.Integer(
        string="BoM Version",
        related="bom_id.version",
        readonly=True,
    )
    product_version = fields.Integer(
        string="Product Version",
        related="bom_id.product_tmpl_id.version",
        readonly=True,
    )

    def _get_sync_values(self):
        self.ensure_one()
        attr_ids = tuple(sorted(self.bom_product_template_attribute_value_ids.ids))
        return (self.product_id.id, *attr_ids)

    def _find_live_ecos_for_boms(self, bom_ids):
        if not bom_ids:
            return self.env["mrp.eco"].sudo()
        return self.env["mrp.eco"].sudo().search(
            [
                ("bom_id", "in", list(bom_ids)),
                ("bom_id.active", "=", True),
                ("state", "in", ("progress", "rebase")),
                ("active", "=", True),
            ]
        )

    def _refresh_eco_rebase_state(self, ecos):
        for eco in ecos:
            has_pending = bool(eco.bom_rebase_ids or eco.previous_change_ids)
            desired = "rebase" if has_pending else "progress"
            if eco.state in ("progress", "rebase") and eco.state != desired:
                eco.state = desired

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if self.env.context.get("plm_skip_rebase"):
            return lines
        active_lines = lines.filtered(lambda ln: ln.bom_id and ln.bom_id.active)
        if not active_lines:
            return lines
        ecos = self._find_live_ecos_for_boms(active_lines.mapped("bom_id").ids)
        if not ecos:
            return lines
        change_model = self.env["mrp.eco.bom.change"].sudo()
        ecos_by_bom = {}
        for eco in ecos:
            ecos_by_bom.setdefault(eco.bom_id.id, self.env["mrp.eco"].sudo())
            ecos_by_bom[eco.bom_id.id] |= eco
        for line in active_lines:
            for eco in ecos_by_bom.get(line.bom_id.id, ()):
                change_model.create(
                    {
                        "rebase_id": eco.id,
                        "change_type": "add",
                        "bom_line_id": line.id,
                        "product_id": line.product_id.id,
                        "old_product_qty": 0.0,
                        "new_product_qty": line.product_qty,
                        "old_uom_id": False,
                        "new_uom_id": line.uom_id.id,
                        "old_operation_id": False,
                        "new_operation_id": line.operation_id.id or False,
                    }
                )
        self._refresh_eco_rebase_state(ecos)
        return lines

    def write(self, vals):
        watched = {"product_id", "product_qty", "uom_id", "operation_id"}
        if self.env.context.get("plm_skip_rebase") or not watched.intersection(vals):
            return super().write(vals)

        tracked_lines = self.filtered(lambda ln: ln.bom_id and ln.bom_id.active)
        ecos = self._find_live_ecos_for_boms(tracked_lines.mapped("bom_id").ids)
        snapshots = {
            ln.id: {
                "bom_id": ln.bom_id.id,
                "product_id": ln.product_id.id,
                "product_qty": ln.product_qty,
                "uom_id": ln.uom_id.id,
                "operation_id": ln.operation_id.id or False,
            }
            for ln in tracked_lines
        }
        res = super().write(vals)
        if not ecos:
            return res

        change_model = self.env["mrp.eco.bom.change"].sudo()
        ecos_by_bom = {}
        for eco in ecos:
            ecos_by_bom.setdefault(eco.bom_id.id, self.env["mrp.eco"].sudo())
            ecos_by_bom[eco.bom_id.id] |= eco

        for line in tracked_lines:
            snap = snapshots.get(line.id)
            if not snap:
                continue
            target_ecos = ecos_by_bom.get(snap["bom_id"])
            if not target_ecos:
                continue
            for eco in target_ecos:
                existing = eco.bom_rebase_ids.filtered(
                    lambda ch, lid=line.id: ch.bom_line_id.id == lid
                )[:1]
                if snap["product_id"] != line.product_id.id:
                    if existing and existing.change_type == "add":
                        existing.write(
                            {
                                "product_id": line.product_id.id,
                                "new_product_qty": line.product_qty,
                                "new_uom_id": line.uom_id.id,
                                "new_operation_id": line.operation_id.id or False,
                            }
                        )
                    else:
                        if existing:
                            existing.write(
                                {
                                    "change_type": "remove",
                                    "bom_line_id": False,
                                    "new_product_qty": 0.0,
                                    "new_uom_id": False,
                                    "new_operation_id": False,
                                }
                            )
                        else:
                            change_model.create(
                                {
                                    "rebase_id": eco.id,
                                    "change_type": "remove",
                                    "product_id": snap["product_id"],
                                    "old_product_qty": snap["product_qty"],
                                    "old_uom_id": snap["uom_id"],
                                    "old_operation_id": snap["operation_id"],
                                    "new_product_qty": 0.0,
                                }
                            )
                        change_model.create(
                            {
                                "rebase_id": eco.id,
                                "change_type": "add",
                                "bom_line_id": line.id,
                                "product_id": line.product_id.id,
                                "old_product_qty": 0.0,
                                "new_product_qty": line.product_qty,
                                "new_uom_id": line.uom_id.id,
                                "new_operation_id": line.operation_id.id or False,
                            }
                        )
                    continue

                rounding = eco._effective_qty_rounding(line.uom_id)
                changed = (
                    float_compare(
                        snap["product_qty"], line.product_qty, precision_rounding=rounding
                    )
                    != 0
                    or snap["uom_id"] != line.uom_id.id
                    or snap["operation_id"] != (line.operation_id.id or False)
                )
                if not changed:
                    continue

                if existing:
                    if existing.change_type == "add":
                        existing.write(
                            {
                                "new_product_qty": line.product_qty,
                                "new_uom_id": line.uom_id.id,
                                "new_operation_id": line.operation_id.id or False,
                            }
                        )
                    else:
                        reverted = (
                            float_compare(
                                existing.old_product_qty,
                                line.product_qty,
                                precision_rounding=rounding,
                            )
                            == 0
                            and existing.old_uom_id.id == line.uom_id.id
                            and (existing.old_operation_id.id or False)
                            == (line.operation_id.id or False)
                        )
                        if reverted:
                            existing.unlink()
                        else:
                            existing.write(
                                {
                                    "new_product_qty": line.product_qty,
                                    "new_uom_id": line.uom_id.id,
                                    "new_operation_id": line.operation_id.id or False,
                                }
                            )
                else:
                    change_model.create(
                        {
                            "rebase_id": eco.id,
                            "change_type": "update",
                            "bom_line_id": line.id,
                            "product_id": line.product_id.id,
                            "old_product_qty": snap["product_qty"],
                            "new_product_qty": line.product_qty,
                            "old_uom_id": snap["uom_id"],
                            "new_uom_id": line.uom_id.id,
                            "old_operation_id": snap["operation_id"],
                            "new_operation_id": line.operation_id.id or False,
                        }
                    )

        self._refresh_eco_rebase_state(ecos)
        return res

    def unlink(self):
        if self.env.context.get("plm_skip_rebase"):
            return super().unlink()

        tracked_lines = self.filtered(lambda ln: ln.bom_id and ln.bom_id.active)
        ecos = self._find_live_ecos_for_boms(tracked_lines.mapped("bom_id").ids)
        if not ecos:
            return super().unlink()

        ecos_by_bom = {}
        for eco in ecos:
            ecos_by_bom.setdefault(eco.bom_id.id, self.env["mrp.eco"].sudo())
            ecos_by_bom[eco.bom_id.id] |= eco

        pending_ops = []
        for line in tracked_lines:
            for eco in ecos_by_bom.get(line.bom_id.id, ()):
                existing = eco.bom_rebase_ids.filtered(
                    lambda ch, lid=line.id: ch.bom_line_id.id == lid
                )[:1]
                pending_ops.append(
                    {
                        "eco": eco,
                        "existing": existing,
                        "product_id": line.product_id.id,
                        "product_qty": line.product_qty,
                        "uom_id": line.uom_id.id,
                        "operation_id": line.operation_id.id or False,
                    }
                )

        res = super().unlink()
        change_model = self.env["mrp.eco.bom.change"].sudo()
        for op in pending_ops:
            existing = op["existing"]
            if existing and existing.exists():
                if existing.change_type == "add":
                    existing.unlink()
                else:
                    existing.write(
                        {
                            "change_type": "remove",
                            "bom_line_id": False,
                            "new_product_qty": 0.0,
                            "new_uom_id": False,
                            "new_operation_id": False,
                        }
                    )
            else:
                change_model.create(
                    {
                        "rebase_id": op["eco"].id,
                        "change_type": "remove",
                        "product_id": op["product_id"],
                        "old_product_qty": op["product_qty"],
                        "old_uom_id": op["uom_id"],
                        "old_operation_id": op["operation_id"],
                        "new_product_qty": 0.0,
                    }
                )
        self._refresh_eco_rebase_state(ecos)
        return res


class MrpBomByproduct(models.Model):
    _inherit = "mrp.bom.byproduct"

    def _get_sync_values(self):
        self.ensure_one()
        attr_ids = tuple(sorted(self.bom_product_template_attribute_value_ids.ids))
        return (self.product_id.id, *attr_ids)


class MrpRoutingWorkcenter(models.Model):
    _inherit = "mrp.routing.workcenter"

    def _get_sync_values(self):
        self.ensure_one()
        attr_ids = tuple(sorted(self.bom_product_template_attribute_value_ids.ids))
        return (self.name or "", *attr_ids)
