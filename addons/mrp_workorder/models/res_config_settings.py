# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    group_mrp_wo_shop_floor = fields.Boolean(
        string="Shop Floor",
        implied_group="mrp_workorder.group_mrp_wo_shop_floor",
        help="Run manufacturing operations from the fullscreen Shop Floor workspace.",
    )
    group_mrp_wo_tablet_timer = fields.Boolean(
        string="Timer",
        implied_group="mrp_workorder.group_mrp_wo_tablet_timer",
        help="Show live elapsed duration timers on Shop Floor work order cards.",
    )
    wo_shop_floor_maximum_card_count = fields.Integer(
        string="Maximum number of cards per page",
        config_parameter="mrp_workorder.wo_shop_floor_maximum_card_count",
        default=40,
        help="Cap how many manufacturing orders load per Shop Floor page.",
    )
    show_shopfloor_demo_sheet = fields.Boolean(
        string="Show Shop Floor Demo Sheet Link",
        compute="_compute_show_shopfloor_demo_sheet",
        help="The demo sheet link is shown when work orders are enabled and demo data exists.",
    )

    @api.depends("group_mrp_routings")
    def _compute_show_shopfloor_demo_sheet(self):
        has_demo = bool(
            self.env["ir.module.module"]
            .sudo()
            .search_count([("demo", "=", True), ("state", "=", "installed")])
        )
        for cfg in self:
            cfg.show_shopfloor_demo_sheet = bool(cfg.group_mrp_routings and has_demo)

    _positive_shop_floor_card_limit = models.Constraint(
        "CHECK (wo_shop_floor_maximum_card_count > 0)",
        "The Shop Floor per-page card limit must be greater than zero.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if (
                "wo_shop_floor_maximum_card_count" in vals
                and (vals["wo_shop_floor_maximum_card_count"] or 0) <= 0
            ):
                raise ValidationError(
                    self.env._("Maximum number of cards per page must be a positive integer.")
                )
        return super().create(vals_list)

    @api.constrains("wo_shop_floor_maximum_card_count")
    def _check_positive_card_cap(self):
        for cfg in self:
            if cfg.wo_shop_floor_maximum_card_count <= 0:
                raise ValidationError(
                    self.env._("Maximum number of cards per page must be a positive integer.")
                )

    def set_values(self):
        self._check_positive_card_cap()
        super().set_values()
        if self.env.user.has_group("mrp.group_mrp_manager"):
            byprod_step = self.env.ref(
                "mrp_workorder.test_type_register_byproducts",
                raise_if_not_found=False,
            )
            if byprod_step:
                byprod_step.sudo().write({"active": bool(self.group_mrp_byproducts)})

    def action_print_shop_floor_demo_sheet(self):
        return {
            "type": "ir.actions.act_url",
            "url": "/mrp_workorder/pdf/demo_sheet",
            "target": "new",
        }

    def action_print_shop_floor_barcode_commands(self):
        return {
            "type": "ir.actions.act_url",
            "url": "/mrp_workorder/pdf/barcode_commands",
            "target": "new",
        }
