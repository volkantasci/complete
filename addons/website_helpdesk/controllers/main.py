# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

import werkzeug.exceptions
from markupsafe import Markup, escape
from odoo import SUPERUSER_ID, http
from odoo.addons.website.controllers.form import WebsiteForm
from odoo.addons.website.controllers.main import Website
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools import email_normalize, html2plaintext

TEAM_SLUG_URL_RE = re.compile(r"^/helpdesk/[^/]+-\d+/?$")
MAX_AUTOCOMPLETE = 10


def _plain_excerpt(raw_html: str, limit: int = 190) -> str:
    cleaned = " ".join(html2plaintext(raw_html or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


class HelpdeskCenterController(http.Controller):
    def _eligible_teams(self, website=None):
        site = website or request.env.website
        is_manager = request.env.user.has_group("helpdesk.group_helpdesk_manager")
        domain = [
            ("use_website_helpdesk_form", "=", True),
            ("active", "=", True),
            "|",
            ("website_id", "=", site.id),
            ("website_id", "=", False),
        ]
        if not is_manager:
            domain.append(("is_published", "=", True))
        return request.env["helpdesk.team"].sudo().search(domain, order="sequence asc, id asc")

    def _can_view_team(self, team) -> bool:
        if not team or not team.exists() or not team.active or not team.use_website_helpdesk_form:
            return False
        if team.website_id and team.website_id.id != request.env.website.id:
            return False
        if team.is_published:
            return True
        return request.env.user.has_group("helpdesk.group_helpdesk_manager")

    def _sitemap_helpdesk(env, rule, qs):
        if qs and qs.lower() not in "/helpdesk":
            return
        site = env.website or env["website"].sudo().search([], limit=1)
        teams = (
            env["helpdesk.team"]
            .sudo()
            .search(
                [
                    ("use_website_helpdesk_form", "=", True),
                    ("is_published", "=", True),
                    ("active", "=", True),
                    "|",
                    ("website_id", "=", site.id),
                    ("website_id", "=", False),
                ]
            )
        )
        if not teams:
            return
        yield {"loc": "/helpdesk"}
        for team in teams:
            if not team.show_knowledge_base:
                yield {"loc": team.website_url}

    def _sitemap_helpdesk_kb(env, rule, qs):
        site = env.website or env["website"].sudo().search([], limit=1)
        teams = (
            env["helpdesk.team"]
            .sudo()
            .search(
                [
                    ("use_website_helpdesk_form", "=", True),
                    ("is_published", "=", True),
                    ("active", "=", True),
                    "|",
                    ("website_id", "=", site.id),
                    ("website_id", "=", False),
                ]
            )
        )
        for team in teams:
            if team.show_knowledge_base:
                loc = team.get_knowledge_base_url()
                if not qs or qs.lower() in loc.lower():
                    yield {"loc": loc}

    def _format_search_results(self, search_type: str, records, options: dict) -> list[dict]:
        """Extension hook returning formatted unified result cards with numeric score."""
        return []

    def _run_helpcenter_search(self, team, term: str, searches: dict) -> tuple[list[dict], int]:
        filter_types = team._helpcenter_filter_types()
        if not filter_types:
            return [], 0
        requested_type = searches.get("type") or ""
        active_types = (
            [requested_type] if requested_type in filter_types else list(filter_types.keys())
        )
        options = team._get_search_options(searches)
        combined = []
        seen_keys = set()
        for stype in active_types:
            try:
                _cnt, details, _fuzzy = request.env.website._search_with_fuzzy(
                    stype,
                    term,
                    offset=0,
                    limit=60,
                    order="name asc",
                    options=options,
                )
            except Exception:
                details = []
            for bucket in details:
                recs = bucket.get("results")
                if not recs:
                    continue
                for entry in self._format_search_results(stype, recs, options):
                    dedup = (entry.get("model"), entry.get("res_id"), entry.get("url"))
                    if dedup not in seen_keys:
                        seen_keys.add(dedup)
                        combined.append(entry)
        combined.sort(
            key=lambda item: (-float(item.get("score", 0.0)), item.get("name", "").lower())
        )
        return combined, len(combined)

    @http.route(
        ["/helpdesk", '/helpdesk/<model("helpdesk.team"):team>'],
        type="http",
        auth="public",
        website=True,
        sitemap=_sitemap_helpdesk,
    )
    def helpdesk_index(self, team=None, contact_form=None, **kwargs):
        teams = self._eligible_teams()
        if team is None:
            if not teams:
                raise werkzeug.exceptions.NotFound()
            if len(teams) == 1:
                only = teams[0]
                dest = (
                    only.get_knowledge_base_url()
                    if only.show_knowledge_base and not contact_form
                    else only.website_url
                )
                return request.redirect(dest, code=302)
            return request.render(
                "website_helpdesk.helpdesk_all_team",
                {"teams": teams, "main_object": request.env.website},
            )

        if not self._can_view_team(team.sudo()):
            raise werkzeug.exceptions.NotFound()
        team_rec = team.sudo()
        if team_rec.show_knowledge_base and not contact_form:
            return request.redirect(team_rec.get_knowledge_base_url(), code=302)

        team_rec._ensure_submit_form_view()
        form_template = (
            team_rec.website_form_view_id.key
            if team_rec.website_form_view_id
            else "website_helpdesk.ticket_submit_form"
        )
        user = request.env.user
        default_vals = {}
        if not user._is_public():
            partner = user.partner_id
            default_vals = {
                "partner_name": partner.name or "",
                "partner_email": partner.email or "",
                "partner_phone": partner.phone or "",
                "partner_company_name": partner.parent_name or "",
            }
        return request.render(
            "website_helpdesk.team",
            {
                "team": team_rec,
                "multiple_teams": len(teams) > 1,
                "main_object": team_rec,
                "form_template": form_template,
                "default_values": default_vals,
            },
        )

    @http.route(
        '/helpdesk/<model("helpdesk.team"):team>/knowledgebase',
        type="http",
        auth="public",
        website=True,
        sitemap=_sitemap_helpdesk_kb,
    )
    def helpdesk_knowledgebase(self, team, search="", type="", date="", tag="", **kwargs):
        if not self._can_view_team(team.sudo()):
            raise werkzeug.exceptions.NotFound()
        team_rec = team.sudo()
        if not team_rec.show_knowledge_base:
            return request.redirect(team_rec.website_url, code=302)

        query = (search or "").strip()
        searches = {"search": query, "type": type or "", "date": date or "", "tag": tag or ""}
        filter_types = team_rec._helpcenter_filter_types()
        filter_tags = team_rec._helpcenter_filter_tags(search_type=type or None)
        values = {
            "team": team_rec,
            "main_object": team_rec,
            "search": query,
            "searches": searches,
            "filter_types": filter_types,
            "filter_tags": filter_tags,
            "is_landing": not bool(query or type or date or tag),
            "show_date_filter": True,
            "show_type_filter": len(filter_types) >= 2,
            "show_tag_filter": len(filter_tags) >= 2,
            "plain_excerpt": _plain_excerpt,
        }
        if not values["is_landing"]:
            results, total = self._run_helpcenter_search(team_rec, query, searches)
            values.update({"search_results": results, "search_count": total})
            return request.render("website_helpdesk.search_results", values)
        return request.render("website_helpdesk.knowledge_base", values)

    @http.route(
        "/your-ticket-has-been-submitted",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def ticket_submitted_confirmation(self, **kwargs):
        response = request.render("website_helpdesk.ticket_submited", {})
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return response

    @http.route(
        '/helpdesk/<model("helpdesk.team"):team>/knowledgebase/autocomplete',
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def helpdesk_kb_autocomplete(self, team, term="", **kwargs):
        if not self._can_view_team(team.sudo()):
            raise werkzeug.exceptions.NotFound()
        team_rec = team.sudo()
        if not team_rec.show_knowledge_base:
            raise werkzeug.exceptions.NotFound()
        needle = (term or "").strip()
        if len(needle) < 3:
            return {"results": [], "total": 0, "showMore": False}
        matches, total = self._run_helpcenter_search(team_rec, needle, {"search": needle})
        tag_hits = [
            {
                "name": tname,
                "icon": "label",
                "url": f"{team_rec.get_knowledge_base_url()}?search={needle}&tag={tname}",
                "kind": "tag",
                "tags": [],
            }
            for tname in team_rec._helpcenter_filter_tags()
            if needle.lower() in tname.lower()
        ][:3]
        rows = [
            {
                "name": item["name"],
                "icon": item.get("icon", "description"),
                "url": item["url"],
                "avatar_url": item.get("avatar_url", ""),
                "tags": item.get("tags", [])[:3],
                "kind": item.get("kind", "record"),
            }
            for item in matches[:MAX_AUTOCOMPLETE]
        ]
        remaining = max(0, MAX_AUTOCOMPLETE - len(rows))
        rows.extend(tag_hits[:remaining])
        return {
            "results": rows,
            "total": total,
            "showMore": total > MAX_AUTOCOMPLETE,
        }


class HelpdeskWebsiteForm(WebsiteForm):
    def _resolve_ticket_partner(self, env_su, values: dict, team):
        email = (values.get("partner_email") or "").strip()
        user = request.env.user
        is_internal = not user._is_public() and user._is_internal()
        partner = env_su["res.partner"]
        if (
            not user._is_public()
            and email
            and (user.partner_id.email or "").strip().lower() == email.lower()
        ):
            partner = user.partner_id.sudo()
        elif email:
            company_id = team.company_id.id if team else env_su.company.id
            partner = env_su["res.partner"].search(
                [
                    ("email", "=ilike", email),
                    "|",
                    ("company_id", "=", company_id),
                    ("company_id", "=", False),
                ],
                order="company_id asc, id asc",
                limit=1,
            )
        if partner:
            if not is_internal and partner.phone and "partner_phone" in values:
                values["partner_phone"] = partner.phone
            return partner
        if email or values.get("partner_name"):
            create_vals = {
                "name": (values.get("partner_name") or email).strip(),
                "email": email or False,
                "phone": values.get("partner_phone") or False,
                "lang": request.lang.code if getattr(request, "lang", None) else env_su.lang,
                "company_id": team.company_id.id if team else False,
            }
            if (
                values.get("partner_company_name")
                and "company_name" in env_su["res.partner"]._fields
            ):
                create_vals["company_name"] = values.get("partner_company_name")
            return env_su["res.partner"].create(create_vals)
        return partner

    def _format_extra_block(self, custom: str, meta: str) -> Markup:
        chunks = []
        if custom and custom.strip():
            rows = Markup("").join(
                Markup("<p>%s</p>") % escape(line)
                for line in custom.strip().splitlines()
                if line.strip()
            )
            chunks.append(Markup("<h4>Other Information</h4>") + rows)
        if meta and meta.strip():
            mrows = Markup("").join(
                Markup("<p class='text-muted small'>%s</p>") % escape(line)
                for line in meta.strip().splitlines()
                if line.strip()
            )
            chunks.append(mrows)
        return Markup("").join(chunks)

    def insert_record(self, req, model_sudo, values, custom, meta=None):
        if model_sudo.model != "helpdesk.ticket":
            return super().insert_record(req, model_sudo, values, custom, meta=meta)
        env_su = req.env(user=SUPERUSER_ID)
        raw_email = (values.get("partner_email") or "").strip()
        if raw_email:
            normalized_email = email_normalize(raw_email, strict=True)
            if not normalized_email:
                raise ValidationError(
                    req.env._("Please enter a valid email address.")
                )
            values["partner_email"] = normalized_email
        team_id = int(values.get("team_id") or 0)
        team = (
            env_su["helpdesk.team"].browse(team_id).exists() if team_id else env_su["helpdesk.team"]
        )
        if not team:
            team = env_su["helpdesk.team"].search(
                [("use_website_helpdesk_form", "=", True), ("is_published", "=", True)],
                order="sequence asc, id asc",
                limit=1,
            )
            if team:
                values["team_id"] = team.id
        partner = self._resolve_ticket_partner(env_su, values, team)
        if partner and not values.get("partner_id"):
            values["partner_id"] = partner.id

        form_user = req.env.user
        is_internal_user = not form_user._is_public() and form_user._is_internal()
        if not is_internal_user:
            # Visitors must not alter the linked partner through inverse/related
            # fields exposed by the public form.
            values.pop("partner_phone", None)
            values.pop("partner_company_name", None)

        base_desc = values.get("description") or ""
        extra_markup = self._format_extra_block(custom or "", meta or "")
        if extra_markup:
            existing_markup = (
                Markup(base_desc)
                if "<" in str(base_desc)
                else Markup("<p>%s</p>") % escape(str(base_desc))
            )
            values["description"] = existing_markup + extra_markup

        ticket = env_su["helpdesk.ticket"].with_context(mail_create_nosubscribe=True).create(values)
        if extra_markup:
            ticket.message_post(
                body=extra_markup,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
        req.session["form_builder_model_model"] = "helpdesk.ticket"
        req.session["form_builder_model"] = model_sudo.name
        req.session["form_builder_id"] = ticket.id
        return ticket.id

    def insert_attachment(self, model_sudo, id_record, files):
        orphan_ids = super().insert_attachment(model_sudo, id_record, files)
        if model_sudo.model == "helpdesk.ticket" and id_record:
            attachments = (
                request.env["ir.attachment"]
                .sudo()
                .search([("res_model", "=", "helpdesk.ticket"), ("res_id", "=", id_record)])
            )
            if attachments:
                attachments.generate_access_token()
                ticket = request.env["helpdesk.ticket"].sudo().browse(id_record).exists()
                comment_subtype = request.env.ref("mail.mt_comment", raise_if_not_found=False)
                if ticket and comment_subtype:
                    att_msgs = ticket.message_ids.filtered(
                        lambda m: bool(m.attachment_ids & attachments)
                    )
                    if att_msgs:
                        att_msgs.sudo().write(
                            {"subtype_id": comment_subtype.id, "is_internal": False}
                        )
                    else:
                        ticket.message_post(
                            body=escape(request.env._("Attached visitor file(s).")),
                            attachment_ids=attachments.ids,
                            message_type="comment",
                            subtype_xmlid="mail.mt_comment",
                        )
        return orphan_ids


class HelpdeskWebsiteLinks(Website):
    @http.route(
        "/website/get_suggested_links", type="jsonrpc", auth="user", website=True, readonly=True
    )
    def get_suggested_link(self, needle, limit=10):
        payload = super().get_suggested_link(needle, limit=limit)
        if isinstance(payload, dict) and payload.get("matching_pages"):
            payload["matching_pages"] = [
                page
                for page in payload["matching_pages"]
                if not TEAM_SLUG_URL_RE.match((page.get("value") or "").strip())
            ]
        return payload
