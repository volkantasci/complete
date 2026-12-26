# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from markupsafe import Markup
from odoo import _, models
from odoo.exceptions import UserError

_MODEL_ECO = "mrp.eco"
_MODEL_ECO_TYPE = "mrp.eco.type"
_MODEL_POINT = "quality.point"
_MODEL_CHECK = "quality.check"
_ECO_TYPE_XMLID = "mrp_plm.ecotype_product_revision"
_MRP_USER_GROUP = "mrp.group_mrp_user"


def find_or_create_open_eco_sudo(env: Any, bom: Any, workorder: Any) -> Any:
    """Return an active open ECO (with draft revision BoM) for the given baseline BoM."""
    eco_env = env[_MODEL_ECO].sudo()
    eco = eco_env.search(
        [
            ("bom_id", "=", bom.id),
            ("state", "in", ("confirmed", "progress")),
            ("active", "=", True),
        ],
        order="id desc",
        limit=1,
    )
    if not eco:
        eco_type = env.ref(_ECO_TYPE_XMLID, raise_if_not_found=False) or env[
            _MODEL_ECO_TYPE
        ].sudo().search([], limit=1)
        eco = eco_env.create(
            {
                "name": (
                    f"Instruction Suggestions ({workorder.name}/{workorder.production_id.name})"
                ),
                "product_tmpl_id": bom.product_tmpl_id.id,
                "bom_id": bom.id,
                "type_id": eco_type.id if eco_type else False,
                "company_id": (bom.company_id or workorder.company_id).id,
            }
        )
    if not eco.new_bom_id and eco.state == "confirmed":
        eco.action_new_revision()
    return eco


def locate_unique_draft_operation(draft_bom: Any, source_op: Any, env: Any) -> Any:
    """Resolve the single matching operation in a revision BoM or fail loudly."""
    target_key = source_op._get_sync_values()
    matches = draft_bom.operation_ids.filtered(lambda op: op._get_sync_values() == target_key)
    if not matches:
        raise UserError(
            env._(
                "Operation '%(op)s' does not exist in draft revision BoM %(bom)s.",
                op=source_op.name,
                bom=draft_bom.display_name,
            )
        )
    if len(matches) > 1:
        raise UserError(
            env._(
                "Multiple operations match '%(op)s' in draft revision BoM %(bom)s. "
                "Apply the instruction change directly inside the ECO.",
                op=source_op.name,
                bom=draft_bom.display_name,
            )
        )
    return matches[0]


def _resequence_draft_points(
    workorder: Any, draft_op: Any, keep_ids: set[int] | None = None
) -> None:
    keep_ids = keep_ids or set()
    remaining = list(draft_op.quality_point_ids.sudo().sorted(key=lambda p: (p.sequence, p.id)))
    ordered_draft: list[Any] = []
    claimed_ids: set[int] = set()
    for chk in workorder.check_ids.ordered_checks():
        src_pt = chk.point_id.sudo()
        if not src_pt:
            continue
        chosen = None
        if src_pt.operation_id == draft_op and src_pt.id not in claimed_ids:
            chosen = src_pt
        else:
            key = src_pt._get_sync_values()
            for candidate in remaining:
                if candidate.id not in claimed_ids and candidate._get_sync_values() == key:
                    chosen = candidate
                    break
            if not chosen:
                base_key = key[:-1]
                for candidate in remaining:
                    if (
                        candidate.id not in claimed_ids
                        and candidate._get_sync_values()[:-1] == base_key
                    ):
                        chosen = candidate
                        break
        if chosen:
            ordered_draft.append(chosen)
            claimed_ids.add(chosen.id)
    for leftover in remaining:
        if leftover.id not in claimed_ids:
            ordered_draft.append(leftover)
    for idx, pt in enumerate(ordered_draft, start=1):
        if pt.id in keep_ids:
            continue
        target_seq = idx * 10
        if pt.sequence != target_seq:
            pt.write({"sequence": target_seq})


class PlmWorkorderQualityPoint(models.Model):
    _inherit = _MODEL_POINT

    def _get_sync_values(self) -> tuple[int, str, int, int, int]:
        self.ensure_one()
        return (
            self.test_type_id.id or 0,
            self.title or "",
            self.bom_line_id.product_id.id or 0,
            self.byproduct_id.product_id.id or 0,
            self.sequence or 0,
        )


class PlmWorkorderQualityCheck(models.Model):
    _inherit = _MODEL_CHECK

    def add_check_in_chain(self, notify_bom: bool = False) -> bool:
        self.ensure_one()
        wo = self.workorder_id
        bom = wo.production_id.bom_id if (wo and wo.production_id) else False
        can_route_eco = bool(
            wo and bom and wo.operation_id and self.env.user.has_group(_MRP_USER_GROUP)
        )
        result = super().add_check_in_chain(notify_bom=False if can_route_eco else notify_bom)
        if not can_route_eco:
            return result

        eco = find_or_create_open_eco_sudo(self.env, bom, wo)
        if not eco.new_bom_id:
            return result
        draft_op = locate_unique_draft_operation(eco.new_bom_id, wo.operation_id, self.env)
        raw_title = self.title or self.name or _("Step")
        vals: dict[str, Any] = {
            "title": _("New Step Suggestion: %(name)s", name=raw_title),
            "operation_id": draft_op.id,
            "test_type_id": self.test_type_id.id,
            "team_id": self.team_id.id,
            "company_id": eco.company_id.id,
            "note": self.note,
            "worksheet_document": self.worksheet_document,
        }
        if self.component_id:
            matching_line = eco.new_bom_id.bom_line_ids.filtered(
                lambda ln: ln.product_id == self.component_id
            )[:1]
            if matching_line:
                vals["bom_line_id"] = matching_line.id
        suggested_pt = (
            self.env[_MODEL_POINT]
            .with_context(default_operation_id=draft_op.id)
            .sudo()
            .create(vals)
        )
        self.sudo().write({"point_id": suggested_pt.id})
        _resequence_draft_points(wo, draft_op, keep_ids={suggested_pt.id})
        eco.message_post(
            body=Markup(
                "<p><strong>Shop Floor addition</strong> (%s / %s): drafted step <em>%s</em>.</p>"
            )
            % (wo.production_id.name, wo.name, suggested_pt.title)
        )
        return result
