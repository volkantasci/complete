# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models

from ..models.quality_extensions import UNIT_COUNT_CODE


class TrEdispatchCountLine(models.TransientModel):
    _name = "l10n_tr.edispatch.count.line"
    _description = "Turkish e-Dispatch Wizard Count Line"
    _inherit = ["l10n_tr.edispatch.count.mixin"]

    wizard_id = fields.Many2one(
        "quality.check.wizard", "Quality Wizard", ondelete="cascade", required=True
    )
    response_line_id = fields.Many2one(
        "l10n_tr.edispatch.response.line", "Response Line", ondelete="cascade", required=True
    )
    product_id = fields.Many2one(
        "product.product", "Product", related="response_line_id.product_id"
    )
    product_uom_qty = fields.Float("Demand", related="response_line_id.product_uom_qty")
    uom_id = fields.Many2one("uom.uom", "Unit of Measure", related="response_line_id.uom_id")


class TrUnitCountCheckWizard(models.TransientModel):
    _inherit = "quality.check.wizard"

    quality_state = fields.Selection(
        related="current_check_id.quality_state", readonly=True, string="Check Status"
    )
    l10n_tr_count_line_ids = fields.One2many(
        "l10n_tr.edispatch.count.line",
        "wizard_id",
        "e-Response - Unit Count",
        compute="_compute_l10n_tr_count_line_ids",
        readonly=False,
        store=True,
    )

    @api.depends(
        "current_check_id",
        "current_check_id.test_type",
        "current_check_id.l10n_tr_response_line_ids",
    )
    def _compute_l10n_tr_count_line_ids(self):
        for wiz in self:
            chk = wiz.current_check_id
            cmds = [Command.clear()]
            if chk and chk.test_type == UNIT_COUNT_CODE:
                for resp_line in chk.l10n_tr_response_line_ids:
                    cmds.append(
                        Command.create(
                            {
                                "response_line_id": resp_line.id,
                                **resp_line._l10n_tr_get_counted_values(),
                            }
                        )
                    )
            wiz.l10n_tr_count_line_ids = cmds

    def _l10n_tr_apply_count(self):
        for wiz in self:
            for item in wiz.l10n_tr_count_line_ids:
                item.response_line_id.write(item._l10n_tr_get_counted_values())

    def do_pass(self):
        self._l10n_tr_apply_count()
        return super().do_pass()

    def do_fail(self):
        self._l10n_tr_apply_count()
        return super().do_fail()
