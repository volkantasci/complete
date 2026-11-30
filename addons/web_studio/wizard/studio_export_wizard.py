# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

from ..models.studio_export import DEFAULT_METADATA_MODELS


class StudioExportWizardData(models.TransientModel):
    _name = "studio.export.wizard.data"
    _description = "Studio Export Data Line"

    model = fields.Char(required=True)
    model_name = fields.Char(compute="_compute_model_name", store=True)
    res_id = fields.Many2oneReference(model_field="model", required=True)
    name = fields.Char()
    xmlid = fields.Char()
    pre = fields.Boolean(default=False)
    post = fields.Boolean(default=False)
    studio = fields.Boolean(default=True)
    is_demo_data = fields.Boolean(default=False)

    @api.depends("model")
    def _compute_model_name(self):
        ir_model = self.env["ir.model"].sudo()
        for line in self:
            m = ir_model.search([("model", "=", line.model)], limit=1)
            line.model_name = m.name if m else (line.model or "")


class StudioExportWizard(models.TransientModel):
    _name = "studio.export.wizard"
    _description = "Studio Export Wizard"

    default_export_data = fields.Many2many(
        "studio.export.wizard.data",
        relation="rel_studio_export_wizard_data",
        column1="wizard_id",
        column2="data_id",
        string="Studio Customizations",
        default=lambda self: self._default_export_data_lines(),
    )
    include_additional_data = fields.Boolean(
        string="Include Data",
        default=False,
    )
    include_demo_data = fields.Boolean(
        string="Include Demo Data",
        default=False,
    )
    additional_models = fields.Many2many(
        "studio.export.model",
        string="Additional Models",
        compute="_compute_additional_models",
    )
    additional_export_data = fields.Many2many(
        "studio.export.wizard.data",
        relation="rel_studio_export_wizard_additional_data",
        column1="wizard_id",
        column2="data_id",
        string="Additional Data Lines",
        compute="_compute_additional_export_data",
    )

    @api.model
    def _default_export_data_lines(self):
        imd_rows = (
            self.env["ir.model.data"]
            .sudo()
            .search(
                [
                    ("studio", "=", True),
                    ("model", "in", list(DEFAULT_METADATA_MODELS)),
                ]
            )
        )
        line_model = self.env["studio.export.wizard.data"].sudo()
        created_ids = []
        for row in imd_rows:
            if row.model not in self.env:
                continue
            rec = self.env[row.model].sudo().browse(row.res_id).exists()
            if not rec:
                continue
            if "active" in rec._fields and not rec.active:
                continue
            ln = line_model.create(
                {
                    "model": row.model,
                    "res_id": row.res_id,
                    "name": rec.display_name or row.name,
                    "xmlid": f"{row.module}.{row.name}",
                    "studio": True,
                }
            )
            created_ids.append(ln.id)
        return [(6, 0, created_ids)]

    @api.onchange("include_demo_data", "include_additional_data")
    def _sync_additional_and_demo_flags(self):
        for wiz in self:
            if wiz.include_demo_data and not wiz.include_additional_data:
                wiz.include_additional_data = True
            elif not wiz.include_additional_data and wiz.include_demo_data:
                wiz.include_demo_data = False

    def _compute_additional_models(self):
        all_models = self.env["studio.export.model"].sudo().search([])
        for wiz in self:
            wiz.additional_models = all_models

    @api.depends("include_additional_data", "include_demo_data", "additional_models")
    def _compute_additional_export_data(self):
        line_model = self.env["studio.export.wizard.data"].sudo()
        for wiz in self:
            if not wiz.include_additional_data:
                wiz.additional_export_data = False
                continue
            ids = []
            for em in wiz.additional_models:
                if em.is_demo_data and not wiz.include_demo_data:
                    continue
                for rec in em._get_exportable_records():
                    model_slug = em.model_name.replace(".", "_")
                    ln = line_model.create(
                        {
                            "model": em.model_name,
                            "res_id": rec.id,
                            "name": rec.display_name or str(rec.id),
                            "xmlid": f"studio_customization.{model_slug}_{rec.id}",
                            "studio": False,
                            "is_demo_data": em.is_demo_data,
                        }
                    )
                    ids.append(ln.id)
            wiz.additional_export_data = [(6, 0, ids)]

    def do_export(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "studio_export_action",
            "params": {"wizard_id": self.id},
        }

    def action_configure_models(self):
        self.ensure_one()
        action = self.env.ref("web_studio.action_models_to_export").read()[0]
        return {
            "type": "ir.actions.client",
            "tag": "action_web_studio_leave_with",
            "params": {"action": action},
        }
