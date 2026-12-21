# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from html import escape

from odoo import api, fields, models
from odoo.orm import model_classes
from odoo.tools import BinaryBytes

_FUNCTIONAL_GROUP_MODEL = "res.group.functional"
_RESPONSIBLE_RELATION = "res_group_functional_responsible_id"
_SHIM_INSTALLED = False


def _install_functional_group_inheritance_shim():
    """Keep both definitions of res.group.functional when modules load in any order."""
    global _SHIM_INSTALLED
    if _SHIM_INSTALLED:
        return
    original_add_to_registry = model_classes.add_to_registry

    def add_to_registry(registry, model_def):
        if (
            model_def._name == _FUNCTIONAL_GROUP_MODEL
            and _FUNCTIONAL_GROUP_MODEL not in model_def._inherit
            and _FUNCTIONAL_GROUP_MODEL in registry
        ):
            previous_inherit = model_def._inherit__
            model_def._inherit__ = [*previous_inherit, _FUNCTIONAL_GROUP_MODEL]
            try:
                return original_add_to_registry(registry, model_def)
            finally:
                model_def._inherit__ = previous_inherit
        return original_add_to_registry(registry, model_def)

    model_classes.add_to_registry = add_to_registry
    _SHIM_INSTALLED = True


_install_functional_group_inheritance_shim()


class ResGroupFunctional(
    models.Model,
):
    _name = _FUNCTIONAL_GROUP_MODEL
    _inherit = ["avatar.mixin"]
    _description = "Functional Group"
    _order = "name, id"

    name = fields.Char(string="Group Name", required=True, translate=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    user_ids = fields.Many2many(
        "res.users",
        "res_group_functional_users_rel",
        "group_id",
        "user_id",
        string="Members",
    )
    partner_ids = fields.Many2many(
        "res.partner",
        "res_group_functional_partners_rel",
        "group_id",
        "partner_id",
        string="Contacts",
    )
    responsible_ids: fields.Many2many = fields.Many2many(
        "res.users",
        _RESPONSIBLE_RELATION,
        "group_id",
        "user_id",
        string="Group Responsibles",
        default=lambda self: self.env.user,
        required=True,
        inverse="_inverse_responsible_ids",
    )

    def _generate_monogram_avatar(self):
        self.ensure_one()
        initial = escape((self.name or "?").strip()[:1].upper() or "?")
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" height="180" width="180" '
            'viewBox="0 0 180 180">'
            '<rect fill="#73737f" height="180" width="180"/>'
            f'<text fill="#ffffff" font-family="sans-serif" font-size="104" font-weight="600" '
            f'text-anchor="middle" x="90" y="124">{initial}</text>'
            '</svg>'
        )
        return BinaryBytes(svg.encode("utf-8"), filename=f"avatar_{initial}.svg")

    def _inverse_responsible_ids(self) -> None:
        for group in self:
            missing = group.responsible_ids - group.user_ids
            if missing:
                group.user_ids |= missing

    @api.model_create_multi
    def create(self, vals_list):
        created_groups = super().create(vals_list)
        for group in created_groups:
            updates = {}
            if group.responsible_ids - group.user_ids:
                updates["user_ids"] = [
                    (4, user.id) for user in group.responsible_ids - group.user_ids
                ]
            if not group.image_1920:
                updates["image_1920"] = group._generate_monogram_avatar()
            if updates:
                group.write(updates)
        return created_groups
