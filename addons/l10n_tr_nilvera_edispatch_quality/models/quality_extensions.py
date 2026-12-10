# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError

from .response_lines import _qty_nonzero

UNIT_COUNT_CODE = "unit_count"
STANDARD_PF_CODES = ("passfail", "measure")
LOCKED_PICKING_STATES = ("done", "cancel")
TR_ISO_CODE = "TR"


def _serialize_answer_line(idx, row):
    entry = {
        "Description": row.move_id.description_picking or "",
        "Index": idx,
        "Name": row.product_id.name or "",
        "Oversupply": row._l10n_tr_get_quantity_payload(row.excess_qty),
        "Received": row._l10n_tr_get_quantity_payload(row.received_qty),
        "Rejected": row._l10n_tr_get_quantity_payload(row.rejected_qty),
        "SellerCode": row.product_id.default_code or "",
        "Short": row._l10n_tr_get_quantity_payload(row.missing_qty),
    }
    note = (row.rejection_reason or "").strip()
    if note:
        entry["RejectReason"] = note
    price = row._l10n_tr_get_unit_price()
    if price is not None:
        entry["LineTotal"] = price * row.received_qty
        entry["QuantityPrice"] = price
    return entry


class TrUnitCountQualityPoint(models.Model):
    _inherit = "quality.point"

    l10n_tr_show_unit_count = fields.Boolean(
        "Allow Turkish Unit Count", compute="_compute_l10n_tr_show_unit_count"
    )

    @api.depends("company_id.partner_id.country_id.code", "picking_type_ids.code")
    def _compute_l10n_tr_show_unit_count(self) -> None:
        for pt in self:
            is_tr = pt.company_id.country_id.code == TR_ISO_CODE
            codes = pt.picking_type_ids.mapped("code")
            pt.l10n_tr_show_unit_count = (
                is_tr and bool(codes) and all(c == "incoming" for c in codes)
            )

    @api.onchange("test_type_id")
    def _onchange_l10n_tr_unit_count_measure_on(self) -> None:
        if self.test_type_id.technical_name == UNIT_COUNT_CODE:
            self.measure_on = "operation"

    @api.constrains("test_type_id", "picking_type_ids", "measure_on", "company_id")
    def _check_l10n_tr_unit_count(self) -> None:
        env_tr = self.env._
        for pt in self:
            if pt.test_type_id.technical_name != UNIT_COUNT_CODE:
                continue
            caption = pt.display_name or pt.name or env_tr("Quality Control Point")
            if pt.company_id.country_id.code != TR_ISO_CODE:
                raise ValidationError(
                    env_tr(
                        "Control point '%s' uses e-Response - Unit Count and can only be "
                        "configured for a company located in Türkiye.",
                        caption,
                    )
                )
            if pt.measure_on != "operation":
                raise ValidationError(
                    env_tr(
                        "Control point '%s' uses e-Response - Unit Count and must be evaluated "
                        "per Operation.",
                        caption,
                    )
                )
            invalid_ops = pt.picking_type_ids.filtered(lambda op: op.code != "incoming")
            if not pt.picking_type_ids or invalid_ops:
                names = ", ".join(invalid_ops.mapped("display_name")) or env_tr("(none)")
                raise ValidationError(
                    env_tr(
                        "Control point '%s' uses e-Response - Unit Count and permits only "
                        "incoming Receipt operation types; invalid selection: %s.",
                        caption,
                        names,
                    )
                )


class TrUnitCountQualityCheck(models.Model):
    _inherit = "quality.check"

    l10n_tr_response_line_ids = fields.One2many("l10n_tr.edispatch.response.line", "check_id",
        "e-Response - Unit Count",
        compute="_compute_l10n_tr_response_line_ids",
        readonly=False,
        store=True,
    )

    @api.depends("test_type_id", "test_type_id.technical_name", "picking_id", "picking_id.move_ids")
    def _compute_l10n_tr_response_line_ids(self) -> None:
        for chk in self:
            is_uc = chk.test_type_id.technical_name == UNIT_COUNT_CODE
            if not is_uc or chk.quality_state != "none" or not chk.picking_id:
                continue
            covered = {
                ln.move_id._origin.id or ln.move_id.id
                for ln in chk.l10n_tr_response_line_ids
            }
            additions = [
                Command.create({"move_id": mv.id})
                for mv in chk.picking_id.move_ids
                if (mv._origin.id or mv.id) not in covered and mv.id
            ]
            if additions:
                chk.l10n_tr_response_line_ids = additions

    def _is_pass_fail_applicable(self) -> bool:
        if self.test_type_id.technical_name == UNIT_COUNT_CODE:
            return True
        upstream_fn = getattr(super(), "_is_pass_fail_applicable", None)
        if upstream_fn:
            return upstream_fn()
        return self.test_type_id.technical_name in STANDARD_PF_CODES

    def _l10n_tr_apply_counted_quantities(self) -> None:
        for chk in self:
            picking = chk.picking_id
            if (
                chk.test_type_id.technical_name != UNIT_COUNT_CODE
                or not picking
                or picking.state in LOCKED_PICKING_STATES
            ):
                continue
            picking_moves = picking.move_ids
            for row in chk.l10n_tr_response_line_ids:
                if row.move_id in picking_moves:
                    row.move_id.quantity = row.received_qty

    def do_pass(self):
        outcome = super().do_pass()
        self.with_context()._l10n_tr_apply_counted_quantities()
        return outcome

    def do_fail(self):
        outcome = super().do_fail()
        self.with_context()._l10n_tr_apply_counted_quantities()
        return outcome

    def _l10n_tr_is_full_acceptance(self) -> bool:
        chk = self.ensure_one() or self
        for row in chk.l10n_tr_response_line_ids:
            uom = row.uom_id
            if (
                _qty_nonzero(uom, row.rejected_qty)
                or _qty_nonzero(uom, row.missing_qty)
                or _qty_nonzero(uom, row.excess_qty)
            ):
                return False
        return True

    def _l10n_tr_get_response_payload(self) -> list:
        chk = self.ensure_one() or self
        return [
            _serialize_answer_line(i, row)
            for i, row in enumerate(chk.l10n_tr_response_line_ids)
        ]
