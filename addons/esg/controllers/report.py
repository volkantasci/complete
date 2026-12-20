# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from lxml import html as lxml_html
from markupsafe import Markup
from odoo import fields, http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request


class EsgReportController(http.Controller):
    def _sanitize_html(self, body):
        if not body:
            return ""
        try:
            doc = lxml_html.fromstring(f"<div>{body}</div>")
        except Exception:
            return body
        for element in doc.xpath("//script|//style|//iframe|//object|//embed"):
            element.drop_tree()
        for element in doc.xpath("//*"):
            for attr in list(element.attrib):
                if attr.lower().startswith("on") or attr.lower() in ("srcdoc",):
                    element.attrib.pop(attr, None)
        return "".join(lxml_html.tostring(child, encoding="unicode") for child in doc)

    def _parse_bool(self, value, default=True):
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() not in ("0", "false", "no", "off", "")

    def _get_report_data(self, report):
        return report._get_knowledge_report_data()

    def _get_report_pdf_values(
        self,
        report,
        report_data,
        sections,
        images,
        pdfs,
        include_children,
        include_pdf_files,
        article,
    ):
        return {
            "report": report,
            "report_data": report_data,
            "sections": sections,
            "toc_sections": [{"name": section["name"]} for section in sections],
            "embedded_images": images,
            "embedded_pdfs": pdfs if include_pdf_files else [],
            "include_child_articles": include_children,
            "include_pdf": include_pdf_files,
            "company": report.company_id,
            "company_logo_uri": report_data.get("company_logo_uri", ""),
            "generated_date": fields.Date.context_today(request.env.user),
        }

    def _prepare_sections(self, report, data, include_children):
        root = report.knowledge_article_id
        articles = root
        if include_children:
            articles |= self.env["knowledge.article"].sudo().search(
                [("id", "child_of", root.id), ("id", "!=", root.id)]
            )
        sections = []
        image_attachments = self.env["ir.attachment"].sudo()
        pdf_attachments = self.env["ir.attachment"].sudo()
        ordered = [root] + sorted(
            [article for article in articles if article.id != root.id],
            key=lambda article: (article.sequence or 0, article.id),
        )
        for article in ordered:
            body = self._sanitize_html(article.sudo().body or "")
            rendered = Markup(report._substitute_placeholders(body, data))
            sections.append(
                {
                    "id": article.id,
                    "name": article.sudo().name or report.title,
                    "body": rendered,
                }
            )
            attachments = self.env["ir.attachment"].sudo().search(
                [("res_model", "=", "knowledge.article"), ("res_id", "=", article.id)]
            )
            for attachment in attachments:
                mimetype = attachment.mimetype or ""
                if mimetype.startswith("image/"):
                    image_attachments |= attachment
                elif mimetype == "application/pdf":
                    pdf_attachments |= attachment
        images = []
        for attachment in image_attachments:
            datas = attachment.datas
            if isinstance(datas, bytes):
                datas = datas.decode()
            images.append(
                {
                    "id": attachment.id,
                    "name": attachment.name,
                    "data_uri": f"data:{attachment.mimetype or 'image/png'};base64,{datas}",
                }
            )
        pdfs = []
        for attachment in pdf_attachments:
            datas = attachment.datas
            if isinstance(datas, bytes):
                datas = datas.decode()
            pdfs.append(
                {
                    "id": attachment.id,
                    "name": attachment.name,
                    "url": f"/web/content/{attachment.id}" + "?download=true",
                    "data_uri": f"data:application/pdf;base64,{datas}",
                }
            )
        return sections, images, pdfs

    @http.route(
        "/esg/article/<int:root_article>/esg_report",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def esg_report(self, root_article, include_child_articles=None, include_pdf=None, **kwargs):
        env = request.env
        if not env.user.has_group("esg.esg_group_manager"):
            raise AccessError(env._("Only ESG Administrators can export ESG reports."))
        article = (
            env["knowledge.article"]
            .with_context(active_test=False)
            .browse(int(root_article))
            .exists()
        )
        if not article:
            raise ValidationError(env._("The requested Knowledge article was not found."))
        reports = article.inherited_esg_report_id
        if not reports:
            raise ValidationError(
                env._("This article is not linked to an ESG disclosure report.")
            )
        report = reports[:1]
        report_data = self._get_report_data(report)
        include_children = self._parse_bool(include_child_articles, True)
        include_pdf_files = self._parse_bool(include_pdf, True)
        sections, images, pdfs = self._prepare_sections(
            report, report_data, include_children
        )
        pdf_action = env.ref("esg.action_report_esg_report")
        template_values = self._get_report_pdf_values(
            report,
            report_data,
            sections,
            images,
            pdfs,
            include_children,
            include_pdf_files,
            article,
        )
        pdf_content, _report_type = pdf_action.sudo().with_context(
            force_report_rendering=True
        )._render_qweb_pdf(
            pdf_action.id,
            res_ids=[article.id],
            data=template_values,
        )
        safe_name = (
            re.sub(r"[^A-Za-z0-9_-]+", "_", report.title or "esg_report").strip("_")
            or "esg_report"
        )
        return request.make_response(
            pdf_content,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", f'inline; filename="{safe_name}.pdf"'),
            ],
        )
