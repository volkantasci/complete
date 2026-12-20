# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class KnowledgeArticleEsg(models.Model):
    _inherit = "knowledge.article"

    esg_report_id = fields.One2many(
        "esg.report",
        "knowledge_article_id",
        string="ESG Reports",
        groups="esg.esg_group_manager",
    )
    inherited_esg_report_id = fields.One2many(
        "esg.report",
        "knowledge_article_id",
        string="Inherited ESG Report",
        compute="_compute_inherited_esg_report_id",
        recursive=True,
        groups="esg.esg_group_manager",
    )
    is_esg_report_template = fields.Boolean(
        string="Is ESG Report Template", default=False, index=True
    )

    @api.depends("parent_id", "parent_id.inherited_esg_report_id")
    def _compute_inherited_esg_report_id(self,):
        Report = self.env["esg.report"].sudo()
        for article in self:
            reports = Report.browse()
            current = article.sudo()
            seen = set()
            while current and current.id not in seen:
                seen.add(current.id)
                reports |= Report.search([("knowledge_article_id", "=", current.id)])
                current = current.parent_id
            article.inherited_esg_report_id = reports

    @api.model
    def get_available_templates(self,):
        result = super().get_available_templates()
        hidden = set(
            self.sudo().search([("is_esg_report_template", "=", True)]).ids
        )
        if not hidden:
            return result
        categories = []
        for category in result.get("categories", []):
            templates = [
                template
                for template in category.get("templates", [])
                if template.get("id") not in hidden
            ]
            if templates:
                categories.append({**category, "templates": templates})
        result["categories"] = categories
        if result.get("shared_templates"):
            result["shared_templates"] = [
                template
                for template in result["shared_templates"]
                if template.get("id") not in hidden
            ]
        return result

    def action_export_esg_report_to_pdf(self,):
        self.ensure_one()
        reports = self.inherited_esg_report_id
        if not reports:
            raise ValidationError(
                self.env._("This article is not linked to an ESG disclosure report.")
            )
        report = reports[:1]
        return {
            "type": "ir.actions.act_url",
            "url": f"/esg/article/{report.knowledge_article_id.id}/esg_report",
            "target": "new",
        }
