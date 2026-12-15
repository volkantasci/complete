# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools.image import image_data_uri

PROP_DEFINITION = "worksheet_template_id.worksheet_properties_definition"
TEMPLATE_DOMAIN = (
    "[('res_model', '=', 'planning.slot'), "
    "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
)
IMAGE_MIMETYPES = ("image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif")
REPORT_GROUP_XMLID = "planning.group_field_service_allow_customer_report"


class FieldServiceWorksheetSlot(models.Model):
    _inherit = "planning.slot"

    worksheet_template_id = fields.Many2one(  # slot worksheet
        "worksheet.template",
        string="Worksheet",
        domain=TEMPLATE_DOMAIN,
        index=True,
        check_company=True,
        group_expand="_group_expand_worksheet_template_id",
        ondelete="set null",
    )
    worksheet_properties = fields.Properties(
        "Worksheet Properties",
        definition=PROP_DEFINITION,
        copy=True,
    )
    photo_ids = fields.One2many(
        "ir.attachment",
        "res_id",
        string="Photos",
        domain=lambda self: [
            ("res_model", "=", "planning.slot"),
            ("mimetype", "in", IMAGE_MIMETYPES),
        ],
    )
    has_studio_worksheet_fields = fields.Boolean(
        string="Has Studio Worksheet Fields", compute="_compute_has_studio_worksheet_fields"
    )

    @api.model
    def _group_expand_worksheet_template_id(self, templates, domain):
        return self.env["worksheet.template"].search(
            [("res_model", "=", "planning.slot")], order="sequence, name"
        )

    @api.depends("worksheet_template_id")
    def _compute_has_studio_worksheet_fields(self):  # studio fields marker
        for slot in self:
            slot.has_studio_worksheet_fields = bool(
                slot.worksheet_template_id.sudo().worksheet_properties_definition
            )

    def _get_props_formatted(self, readonly=False):  # formatted props
        self.ensure_one()
        tpl = self.worksheet_template_id
        return tpl._read_formatted_properties(self) if tpl else []

    def _customer_report_enabled(self):
        group = self.env.ref(REPORT_GROUP_XMLID, raise_if_not_found=False)
        if not group:
            return True
        return group.id in self.env.user.all_group_ids.ids or self.env[
            "res.groups"
        ]._is_feature_enabled(REPORT_GROUP_XMLID)

    def _is_intervention_report_available(self):  # report gating
        self.ensure_one()
        if not self._customer_report_enabled():
            return False
        if self.worksheet_template_id:  # explicit template
            return True
        return super()._is_intervention_report_available()

    def _get_is_intervention_report_available_domain(self):  # domain gate
        domain = super()._get_is_intervention_report_available_domain()
        if domain == [("id", "=", 0)]:
            return domain
        return [("worksheet_template_id", "!=", False)]

    def _get_template_fields(self, template):
        values = {}
        if hasattr(super(), "_get_template_fields"):
            values = super()._get_template_fields(template) or {}
        tpl = template.worksheet_template_id if template else False
        if tpl:
            values["worksheet_template_id"] = tpl.id
        return values

    def _prepare_template_values(self):  # template copy values
        values = {}
        if hasattr(super(), "_prepare_template_values"):
            values = super()._prepare_template_values()
        tpl = self.template_id.worksheet_template_id if self.template_id else False
        if tpl:
            values["worksheet_template_id"] = tpl.id
        return values

    def _get_report_photo_data(self):
        self.ensure_one()
        photos = []
        for attachment in self.photo_ids.filtered(lambda a: a.mimetype in IMAGE_MIMETYPES):
            raw = attachment.raw or attachment.db_datas
            if not raw:
                continue
            photos.append(
                {
                    "id": attachment.id,
                    "name": attachment.name or "photo",
                    "data_uri": image_data_uri(raw),
                }
            )
        return photos

    @api.model_create_multi
    def create(self, vals_list):
        slots = super().create(vals_list)
        for slot in slots.filtered(lambda s: s.template_id and not s.worksheet_template_id):
            values = slot._prepare_template_values()  # copy from template
            if values.get("worksheet_template_id"):
                # only when set
                slot.write(values)
        return slots

    def write(self, vals):
        if "template_id" not in vals:
            return super().write(vals)
        res = super().write(vals)
        for slot in self.filtered(lambda s: s.template_id and not s.worksheet_template_id):
            values = slot._prepare_template_values()  # copy from template
            if values.get("worksheet_template_id"):
                # only when set
                slot.write(values)
        return res
