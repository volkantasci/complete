# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import base64
from typing import Any

from markupsafe import Markup
from odoo import _, models

from ..models.quality_models import (
    find_or_create_open_eco_sudo,
    locate_unique_draft_operation,
)

_MODEL_WIZ = "propose.change"
_MODEL_POINT = "quality.point"
_MODEL_ATTACHMENT = "ir.attachment"
_TODO_XMLID = "mail.mail_activity_data_todo"


class PlmProposeChange(models.TransientModel):
    _inherit = _MODEL_WIZ

    def _get_eco(self) -> Any:
        self.ensure_one()
        wo = self.workorder_id
        bom = wo.production_id.bom_id if (wo and wo.production_id) else False
        if not bom:
            return self.env["mrp.eco"].sudo()
        return find_or_create_open_eco_sudo(self.env, bom, wo)

    def _resolve_draft_point(self, eco: Any, source_point: Any) -> Any:
        point_env = self.env[_MODEL_POINT].sudo()
        if not eco or not eco.new_bom_id or not self.workorder_id.operation_id:
            return point_env
        draft_op = locate_unique_draft_operation(
            eco.new_bom_id, self.workorder_id.operation_id, self.env
        )
        if not source_point:
            return point_env
        src_sudo = source_point.sudo()
        if src_sudo.operation_id == draft_op:
            return src_sudo
        target_key = src_sudo._get_sync_values()
        candidates = draft_op.quality_point_ids.sudo()
        exact = candidates.filtered(lambda pt: pt._get_sync_values() == target_key)[:1]
        if exact:
            return exact
        # Draft points are resequenced to the work-order chain order (10, 20, ...), so the
        # sequence part of the sync key can differ from the baseline point being proposed;
        # fall back to the remaining key columns.
        base_key = target_key[:-1]
        return candidates.filtered(lambda pt: pt._get_sync_values()[:-1] == base_key)[:1]

    def _schedule_missing_step_activity(
        self, eco: Any, summary: str, detail: str, attachments: list[Any] | None = None
    ) -> None:
        assignee = eco.product_tmpl_id.responsible_id or eco.user_id or self.env.user
        eco.activity_schedule(
            _TODO_XMLID,
            summary=summary,
            note=Markup("<p>%s</p>") % detail,
            user_id=assignee.id,
        )
        eco.message_post(
            body=Markup("<p><strong>%s</strong> — %s</p>") % (summary, detail),
            attachments=attachments or [],
        )

    def _post_eco_update(
        self, eco: Any, summary: str, attachments: list[Any] | None = None
    ) -> None:
        wo = self.workorder_id
        body = Markup("<p><strong>Shop Floor proposal</strong> (%s / %s): %s</p>") % (
            wo.production_id.name,
            wo.name,
            summary,
        )
        if self.comment:
            body += Markup("<p><em>Comment:</em> %s</p>") % self.comment
        eco.message_post(body=body, attachments=attachments or [])

    def _decode_picture_bytes(self) -> bytes:
        if hasattr(self.picture, "content"):
            return self.picture.content
        return base64.b64decode(self.picture)

    def _do_update_step(self, notify_bom: bool = False) -> None:
        wo = self.workorder_id
        bom = wo.production_id.bom_id if (wo and wo.production_id) else False
        if not bom or not wo.operation_id:
            super()._do_update_step(notify_bom=True)
            return
        step = self.step_id
        source_point = step.point_id if step else self.env[_MODEL_POINT]
        step_label = (step.title or step.name) if step else (self.title or wo.name)
        super()._do_update_step(notify_bom=False)
        eco = self._get_eco()
        draft_pt = self._resolve_draft_point(eco, source_point)
        if draft_pt:
            updates: dict[str, Any] = {}
            if self.title:
                updates["title"] = self.title
            if self.note is not False:
                updates["note"] = self.note
            if updates:
                draft_pt.write(updates)
            self._post_eco_update(
                eco,
                _("Updated draft instruction '%(name)s'.", name=self.title or step_label),
            )
        else:
            self._schedule_missing_step_activity(
                eco,
                _("Manual instruction update needed"),
                self.comment
                or _(
                    "Step '%(name)s' could not be matched in revision %(bom)s.",
                    name=step_label,
                    bom=eco.new_bom_id.display_name,
                ),
            )

    def _do_remove_step(self, notify_bom: bool = False) -> None:
        wo = self.workorder_id
        bom = wo.production_id.bom_id if (wo and wo.production_id) else False
        if not bom or not wo.operation_id:
            super()._do_remove_step(notify_bom=True)
            return
        step = self.step_id
        if not step:
            return
        source_point = step.point_id
        step_label = step.title or step.name
        super()._do_remove_step(notify_bom=False)
        eco = self._get_eco()
        draft_pt = self._resolve_draft_point(eco, source_point)
        if draft_pt:
            draft_pt.unlink()
            self._post_eco_update(
                eco,
                _("Removed draft instruction '%(name)s'.", name=step_label),
            )
        else:
            self._schedule_missing_step_activity(
                eco,
                _("Manual instruction removal needed"),
                self.comment
                or _(
                    "Step '%(name)s' was already absent from revision %(bom)s.",
                    name=step_label,
                    bom=eco.new_bom_id.display_name,
                ),
            )

    def _do_set_picture(self, notify_bom: bool = False) -> None:
        wo = self.workorder_id
        bom = wo.production_id.bom_id if (wo and wo.production_id) else False
        if not bom or not wo.operation_id:
            super()._do_set_picture(notify_bom=True)
            return
        step = self.step_id
        source_point = step.point_id if step else self.env[_MODEL_POINT]
        step_label = (step.title or step.name) if step else (self.title or wo.name)
        super()._do_set_picture(notify_bom=False)
        eco = self._get_eco()
        raw_bytes = self._decode_picture_bytes() if self.picture else b""
        attachments = [("shop_floor_picture.png", raw_bytes)] if raw_bytes else []
        draft_pt = self._resolve_draft_point(eco, source_point)
        if draft_pt:
            if raw_bytes:
                att = (
                    self.env[_MODEL_ATTACHMENT]
                    .sudo()
                    .create(
                        {
                            "name": f"{step_label}.png",
                            "raw": raw_bytes,
                            "res_model": _MODEL_POINT,
                            "res_id": draft_pt.id,
                            "mimetype": "image/png",
                        }
                    )
                )
                existing_note = Markup(draft_pt.note) if draft_pt.note else Markup("")
                img_block = (
                    Markup(
                        '<p><img src="/web/image/%s" alt="Shop Floor suggestion" '
                        'class="img-fluid"/></p>'
                    )
                    % att.id
                )
                draft_pt.write({"note": existing_note + img_block})
            self._post_eco_update(
                eco,
                _("Appended suggested image to draft instruction '%(name)s'.", name=step_label),
                attachments=attachments,
            )
        else:
            self._schedule_missing_step_activity(
                eco,
                _("Manual instruction picture needed"),
                self.comment
                or _(
                    "Attach the uploaded Shop Floor photo for step '%(name)s' on revision %(bom)s.",
                    name=step_label,
                    bom=eco.new_bom_id.display_name,
                ),
                attachments=attachments,
            )
