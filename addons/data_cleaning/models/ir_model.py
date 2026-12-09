# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, fields, models


class DmIrModel(models.Model):
    _inherit = "ir.model"

    hide_merge_action = fields.Boolean(
        string="Hide Merge Action",
        compute="_compute_merge_flags",
    )
    ref_merge_ir_act_server_id = fields.Many2one(
        comodel_name="ir.actions.server",
        string="Contextual Merge Action",
        readonly=True,
        copy=False,
    )
    is_merge_enabled = fields.Boolean(
        string="Can Be Merged",
        compute="_compute_merge_flags",
        search="_search_is_merge_enabled",
    )

    @api.depends("model", "ref_merge_ir_act_server_id")
    def _compute_merge_flags(self):
        for item in self:
            target = self.env.get(item.model)
            disabled = bool(
                item.transient
                or item.abstract
                or target is None
                or getattr(target, "_disable_data_merge", False)
                or getattr(target, "_prevent_merge", False)
            )
            item.hide_merge_action = disabled
            item.is_merge_enabled = bool(item.ref_merge_ir_act_server_id) and not disabled

    @api.model
    def _search_is_merge_enabled(self, operator, value):
        positive = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        return [("ref_merge_ir_act_server_id", "!=" if positive else "=", False)]

    def action_merge_contextual_enable(self, module="data_cleaning"):
        sys_group = self.env.ref("base.group_system")
        server_env = self.env["ir.actions.server"].sudo()
        imd_env = self.env["ir.model.data"].sudo()
        for item in self.sudo():
            if item.hide_merge_action or item.ref_merge_ir_act_server_id:
                continue
            action = server_env.create(
                {
                    "name": _("Merge"),
                    "model_id": item.id,
                    "binding_model_id": item.id,
                    "binding_view_types": "list",
                    "state": "code",
                    "group_ids": [Command.set([sys_group.id])],
                    "code": "action = env['data_merge.record'].action_deduplicates(records)",
                }
            )
            xml_name = f"merge_action_{item.model.replace('.', '_')}"
            existing_imd = imd_env.search(
                [("module", "=", module), ("name", "=", xml_name)], limit=1
            )
            if existing_imd:
                existing_imd.write({"res_id": action.id, "model": "ir.actions.server"})
            else:
                imd_env.create(
                    {
                        "name": xml_name,
                        "module": module,
                        "model": "ir.actions.server",
                        "res_id": action.id,
                        "noupdate": True,
                    }
                )
            item.ref_merge_ir_act_server_id = action.id
        return True

    def action_merge_contextual_disable(self):
        actions = self.sudo().mapped("ref_merge_ir_act_server_id")
        self.sudo().write({"ref_merge_ir_act_server_id": False})
        actions.unlink()
        return True

    def action_merge(self):
        for item in self:
            if item.hide_merge_action:
                continue
            if item.ref_merge_ir_act_server_id:
                item.action_merge_contextual_disable()
            else:
                item.action_merge_contextual_enable()
        return True
