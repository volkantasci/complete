# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup, escape
from odoo import Command, api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import ValidationError
from odoo.tools import html2plaintext

HELPDESK_USER_GROUP = "helpdesk.group_helpdesk_user"
LIVECHAT_FLAG_FIELD = "use_website_helpdesk_livechat"
LIVECHAT_GROUP_XMLID = "website_helpdesk_livechat.group_use_website_helpdesk_livechat"
HELPDESK_TEAM_MODEL = "helpdesk.team"
HELPDESK_TICKET_MODEL = "helpdesk.ticket"
LIVECHAT_CHANNEL_MODEL = "im_livechat.channel"
DISCUSS_CHANNEL_MODEL = "discuss.channel"
SEARCH_PAGE_SIZE = 5


def _render_channel_transcript(channel) -> Markup:
    """Assemble chronological plain-HTML message history for an embedded ticket description."""
    ordered = channel.sudo().message_ids.sorted(
        key=lambda m: (m.date or fields.Datetime.now(), m.id)
    )
    lines = []
    for msg in ordered:
        text = html2plaintext(msg.body or "").strip()
        if not text:
            continue
        author = msg.author_id.display_name or msg.email_from or "Visitor"
        lines.append(Markup("<p><strong>%s:</strong> %s</p>") % (author, text))
    return Markup("").join(lines)


class HelpdeskTeamLivechatBridge(models.Model):
    _inherit = HELPDESK_TEAM_MODEL

    use_website_helpdesk_livechat = fields.Boolean(
        inverse="_inverse_livechat_toggle",
    )

    def _inverse_livechat_toggle(self) -> None:
        self._inverse_use_website_helpdesk_livechat()

    def _inverse_use_website_helpdesk_livechat(self) -> None:
        enabled = self.filtered(LIVECHAT_FLAG_FIELD)
        if enabled:
            enabled._ensure_livechat_channels()
        self._sync_livechat_feature_group()

    def _create_livechat_channel(self) -> None:
        self._ensure_livechat_channels()

    def _ensure_livechat_channels(self) -> None:
        lc_env = self.env[LIVECHAT_CHANNEL_MODEL].sudo()
        for team in self.sudo():
            if not team.name:
                continue
            existing = lc_env.search([("name", "=", team.name)], limit=1)
            if existing:
                continue
            vals = {"name": team.name}
            if team.auto_assignment and team.member_ids:
                vals["user_ids"] = [Command.set(team.member_ids.ids)]
            lc_env.create(vals)

    @api.model
    def _check_use_website_helpdesk_livechat_feature_enabled(self) -> bool:
        return bool(
            self.sudo().search_count(
                [("active", "=", True), ("use_website_helpdesk_livechat", "=", True)],
                limit=1,
            )
        )

    @api.model
    def _check_website_helpdesk_livechat_group(self) -> None:
        self._sync_livechat_feature_group()

    @api.model
    def _sync_livechat_feature_group(self) -> None:
        feature_grp = self.env.ref(LIVECHAT_GROUP_XMLID, raise_if_not_found=False)
        user_grp = self._get_helpdesk_user_group()
        if not feature_grp or not user_grp:
            return
        active = self._check_use_website_helpdesk_livechat_feature_enabled()
        if active and feature_grp not in user_grp.sudo().implied_ids:
            user_grp.sudo().write({"implied_ids": [Command.link(feature_grp.id)]})
        elif not active and feature_grp in user_grp.sudo().implied_ids:
            user_grp.sudo().write({"implied_ids": [Command.unlink(feature_grp.id)]})
            feature_grp.sudo().write({"user_ids": [Command.clear()]})

    def _get_field_check_method(self) -> dict:
        mapping = dict(super()._get_field_check_method())
        mapping["use_website_helpdesk_livechat"] = "_check_website_helpdesk_livechat_group"
        return mapping

    def action_view_channel(self) -> dict:
        self.ensure_one()
        lc = self.env[LIVECHAT_CHANNEL_MODEL].search([("name", "=", self.name)], limit=1)
        if lc:
            return {
                "type": "ir.actions.act_window",
                "name": lc.name,
                "res_model": LIVECHAT_CHANNEL_MODEL,
                "res_id": lc.id,
                "view_mode": "form",
                "views": [(False, "form")],
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Live Chat Channels"),
            "res_model": LIVECHAT_CHANNEL_MODEL,
            "view_mode": "kanban,list,form",
            "views": [(False, "kanban"), (False, "list"), (False, "form")],
        }


class HelpdeskTicketLivechatBridge(models.Model):
    _inherit = HELPDESK_TICKET_MODEL

    origin_channel_id = fields.Many2one(
        comodel_name=DISCUSS_CHANNEL_MODEL,
        string="Origin Live Chat",
        readonly=True,
        index="btree_not_null",
        ondelete="set null",
        copy=False,
    )

    def _assert_channel_readable(self, channel_ids: list[int]):
        if self.env.su or not channel_ids:
            return
        channels = self.env[DISCUSS_CHANNEL_MODEL].browse(channel_ids).exists()
        for ch in channels:
            ch.check_access("read")

    def _prepare_create_values(self, vals_list):
        vals_list = super()._prepare_create_values(vals_list)
        cids = [
            int(v["origin_channel_id"])
            for v in vals_list
            if v.get("origin_channel_id")
        ]
        self._assert_channel_readable(cids)
        return vals_list

    def write(self, vals):
        if vals.get("origin_channel_id"):
            self._assert_channel_readable([int(vals["origin_channel_id"])])
        return super().write(vals)

    def action_open_livechat(self) -> dict:
        self.ensure_one()
        if not self.origin_channel_id:
            return {"type": "ir.actions.act_window_close"}
        if hasattr(self.origin_channel_id, "open_chat_window_action"):
            return self.origin_channel_id.open_chat_window_action()
        return {
            "type": "ir.actions.act_window",
            "name": self.origin_channel_id.display_name,
            "res_model": DISCUSS_CHANNEL_MODEL,
            "res_id": self.origin_channel_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }


class DiscussChannelHelpdeskBridge(models.Model):
    _inherit = DISCUSS_CHANNEL_MODEL

    ticket_ids = fields.One2many(
        comodel_name=HELPDESK_TICKET_MODEL,
        inverse_name="origin_channel_id",
        string="Tickets",
        groups=HELPDESK_USER_GROUP,
    )
    has_helpdesk_ticket = fields.Boolean(
        string="Has Helpdesk Ticket",
        compute="_calc_has_helpdesk_ticket",
        store=True,
        index=True,
    )

    @api.depends("ticket_ids")
    def _calc_has_helpdesk_ticket(self) -> None:
        for ch in self.sudo():
            ch.has_helpdesk_ticket = bool(ch.ticket_ids)

    def _notify_operator_ephemeral(self, body: Markup):
        self.ensure_one()
        partner = self.env.user.partner_id
        self.env.user._bus_send_transient_message(self, body)
        return partner

    def _resolve_visitor_partner(self):
        self.ensure_one()
        operator_pid = self.env.user.partner_id.id
        if hasattr(self, "livechat_customer_partner_ids") and self.livechat_customer_partner_ids:
            return self.livechat_customer_partner_ids[:1]
        others = (
            self.sudo()
            .channel_member_ids.mapped("partner_id")
            .filtered(lambda p: p.id != operator_pid)
        )
        return others[:1]

    def _copy_non_image_attachments(self, ticket):
        self.ensure_one()
        att_env = self.env["ir.attachment"].sudo()
        source_atts = att_env.search(
            [
                ("res_model", "=", DISCUSS_CHANNEL_MODEL),
                ("res_id", "=", self.id),
                "|",
                ("mimetype", "=", False),
                ("mimetype", "not like", "image/%"),
            ]
        )
        for att in source_atts:
            att.copy({"res_model": HELPDESK_TICKET_MODEL, "res_id": ticket.id})

    def execute_command_helpdesk(self, **params):
        """Slash handler for `/ticket <subject>` inside Live Chat threads."""
        self.ensure_one()
        raw = html2plaintext(params.get("body") or "").strip()
        parts = raw.split(None, 1)
        title = (
            parts[1].strip()
            if len(parts) > 1 and parts[0].startswith("/")
            else ("" if raw.startswith("/") else raw)
        )
        if not title:
            hint = Markup("%s <pre>/ticket <i>%s</i></pre>") % (
                self.env._("Open a support ticket directly from this chat with:"),
                self.env._("ticket summary"),
            )
            self._notify_operator_ephemeral(hint)
            return None

        team = (
            self.env[HELPDESK_TEAM_MODEL]
            .sudo()
            .search(
                [("active", "=", True), ("use_website_helpdesk_livechat", "=", True)],
                order="sequence asc, id asc",
                limit=1,
            )
        )
        if not team:
            self._notify_operator_ephemeral(
                Markup("<p>%s</p>")
                % self.env._("No Helpdesk team currently has Live Chat enabled.")
            )
            return None

        visitor = self._resolve_visitor_partner()
        transcript = _render_channel_transcript(self)
        ticket = (
            self.env[HELPDESK_TICKET_MODEL]
            .sudo()
            .create(
                {
                    "name": title,
                    "team_id": team.id,
                    "partner_id": visitor.id if visitor else False,
                    "description": transcript,
                    "origin_channel_id": self.id,
                }
            )
        )
        self._copy_non_image_attachments(ticket)
        link = ticket._get_html_link(title=f"{ticket.name} (#{ticket.ticket_ref or ticket.id})")
        notice = Markup(
            '<span class="o_mail_notification" data-oe-type="create-ticket">%s %s</span>'
        ) % (self.env._("created a new ticket:"), link)
        self.message_post(
            body=notice,
            message_type="notification",
            subtype_xmlid="mail.mt_note",
            is_internal=True,
        )
        return ticket

    @api.model
    def fetch_ticket_by_keyword(
        self, key: str = "", offset: int = 0, limit: int = SEARCH_PAGE_SIZE
    ) -> dict:
        ticket_env = self.env[HELPDESK_TICKET_MODEL]
        tokens = [tok.strip() for tok in (key or "").split() if tok.strip()]
        if not tokens:
            return {"tickets": [], "has_more": False, "next_offset": 0}
        step = max(1, min(int(limit or SEARCH_PAGE_SIZE), 25))
        start = max(0, int(offset or 0))

        # Prioritize explicit tag matches before scanning text and partner fields
        tag_dom = ["|"] * (len(tokens) - 1) + [("tag_ids.name", "ilike", tok) for tok in tokens]
        tag_hits = ticket_env.search(tag_dom, order="id desc")
        field_clauses = []
        for tok in tokens:
            branch = [
                ("name", "ilike", tok),
                ("ticket_ref", "ilike", tok),
                ("partner_name", "ilike", tok),
                ("partner_email", "ilike", tok),
                ("partner_phone", "ilike", tok),
            ]
            if tok.isdigit():
                branch.append(("partner_id", "=", int(tok)))
            field_clauses.extend(["|"] * (len(branch) - 1) + branch)
        text_dom = ["|"] * (len(tokens) - 1) + field_clauses if len(tokens) > 1 else field_clauses
        text_hits = ticket_env.search(text_dom, order="id desc")

        ordered_ids = list(dict.fromkeys(tag_hits.ids + text_hits.ids))
        page_ids = ordered_ids[start : start + step]
        has_more = len(ordered_ids) > start + step
        page_recs = ticket_env.browse(page_ids)
        return {
            "tickets": [
                {
                    "id": tk.id,
                    "name": tk.name or "",
                    "ticket_ref": tk.ticket_ref or str(tk.id),
                    "partner_name": tk.partner_id.display_name if tk.partner_id else "",
                    "url": f"/odoo/all-tickets/{tk.id}",
                    "html_link": str(
                        tk._get_html_link(title=f"{tk.name} (#{tk.ticket_ref or tk.id})")
                    ),
                }
                for tk in page_recs
            ],
            "has_more": has_more,
            "next_offset": start + len(page_ids),
        }

    def execute_command_helpdesk_search(self, **params):
        """Slash handler for `/search_tickets <query>` inside Live Chat threads."""
        self.ensure_one()
        raw = html2plaintext(params.get("body") or "").strip()
        parts = raw.split(None, 1)
        keyword = (
            parts[1].strip()
            if len(parts) > 1 and parts[0].startswith("/")
            else ("" if raw.startswith("/") else raw)
        )
        if not keyword:
            hint = Markup("%s <pre>/search_tickets <i>%s</i></pre>") % (
                self.env._("Find matching helpdesk tickets with:"),
                self.env._("keywords or tag"),
            )
            self._notify_operator_ephemeral(hint)
            return None

        batch = self.fetch_ticket_by_keyword(keyword, offset=0, limit=SEARCH_PAGE_SIZE)
        rows = batch["tickets"]
        if not rows:
            empty = Markup(
                "<p>%s <strong>%s</strong>. %s <code>/search_tickets keyword</code>.</p>"
            ) % (
                self.env._("No matching tickets found for"),
                keyword,
                self.env._("Try searching by tag, reference, subject, or customer using"),
            )
            self._notify_operator_ephemeral(empty)
            return batch

        items_html = Markup("").join(Markup("<li>%s</li>") % Markup(r["html_link"]) for r in rows)
        more_html = Markup("")
        if batch["has_more"]:
            more_html = Markup(
                '<div><a href="#" class="o_load_more text-primary small" '
                'data-keyword="%s" data-offset="%s">%s</a></div>'
            ) % (escape(keyword), batch["next_offset"], self.env._("Load More"))
        body = Markup('<ul class="mb-1 ps-3 o_wh_ticket_search_list">%s</ul>%s') % (
            items_html,
            more_html,
        )
        self._notify_operator_ephemeral(body)
        return batch

    def _store_livechat_extra_fields(self, res: Store.FieldList):
        super()._store_livechat_extra_fields(res)
        ticket_env = self.env[HELPDESK_TICKET_MODEL]
        if not ticket_env.has_access("read"):
            return
        user_pid = self.env.user.partner_id.id

        def _partner_open_tickets(partner):
            root_pid = partner.commercial_partner_id.id or partner.id
            return ticket_env.search(
                [
                    ("partner_id.commercial_partner_id", "=", root_pid),
                    ("fold", "=", False),
                    "|",
                    ("message_partner_ids", "in", [user_pid]),
                    ("team_id.message_partner_ids", "in", [user_pid]),
                ],
                order="write_date desc, id desc",
                limit=5,
            )

        res.many(
            "livechat_customer_partner_ids",
            lambda partner_res: partner_res.many(
                "helpdesk_tickets",
                ["name"],
                value=_partner_open_tickets,
            ),
            only_data=True,
        )


class ChatbotScriptHelpdeskBridge(models.Model):
    _inherit = "chatbot.script"

    ticket_count = fields.Integer(
        string="Tickets",
        compute="_calc_ticket_count",
    )

    def _calc_ticket_count(self) -> None:
        refs = [f"{rec._name},{rec.id}" for rec in self if rec.id]
        counts = {}
        if refs:
            grouped = (
                self.env[HELPDESK_TICKET_MODEL]
                .with_context(active_test=False)
                .sudo()
                ._read_group([("utm_reference", "in", refs)], ["utm_reference"], ["__count"])
            )
            counts = dict(grouped)
        for rec in self:
            rec.ticket_count = counts.get(f"{rec._name},{rec.id}", 0)

    @api.constrains("script_step_ids")
    def _ensure_email_precedes_ticket(self) -> None:
        self._validate_script_steps()

    def _validate_script_steps(self) -> None:
        """Raise when any script path reaches Create Ticket before an Email question."""
        for script in self:
            if script._can_create_ticket_without_email():
                raise ValidationError(
                    self.env._(
                        "Add an Email question step earlier in script '%s' "
                        "before a Create Ticket step.",
                        script.title,
                    )
                )

    def _can_create_ticket_without_email(self) -> bool:
        """Return whether a conversation path reaches Create Ticket before an Email question."""
        self.ensure_one()
        steps = self.script_step_ids.sorted(key=lambda s: (s.sequence, s.id))
        if not any(step.step_type == "create_ticket" for step in steps):
            return False
        first_step = steps[0]
        future_triggers = {}
        for index, step in enumerate(steps):
            answers = set()
            for later_step in steps[index + 1 :]:
                answers.update(later_step.triggering_answer_ids.ids)
            future_triggers[step.id] = answers
        memo = {}

        def walk(step, selected_answers, seen_email):
            selected_id_set = set(selected_answers.ids)
            relevant = selected_id_set & future_triggers.get(step.id, set())
            key = (step.id, frozenset(relevant), seen_email)
            if key in memo:
                return memo[key]
            if step.step_type == "create_ticket":
                result = not seen_email
            elif step.step_type == "question_selection":
                result = False
                next_seen_email = seen_email or False
                for answer in step.answer_ids.sorted(key=lambda a: (a.sequence, a.id)):
                    next_selected = selected_answers | answer
                    next_step = step._fetch_next_step(next_selected)
                    if next_step and walk(
                        next_step, next_selected, next_seen_email
                    ):
                        result = True
                        break
            else:
                next_seen_email = seen_email or step.step_type == "question_email"
                next_step = step._fetch_next_step(selected_answers)
                result = bool(
                    next_step and walk(next_step, selected_answers, next_seen_email)
                )
            memo[key] = result
            return result

        return walk(first_step, self.env["chatbot.script.answer"], False)

    def action_view_tickets(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Tickets"),
            "res_model": HELPDESK_TICKET_MODEL,
            "view_mode": "list,form,kanban",
            "views": [(False, "list"), (False, "form"), (False, "kanban")],
            "domain": [("utm_reference", "=", f"{self._name},{self.id}")],
            "context": {"create": False},
        }


class ChatbotScriptStepHelpdeskBridge(models.Model):
    _inherit = "chatbot.script.step"

    step_type = fields.Selection(
        selection_add=[("create_ticket", "Create Ticket")],
        ondelete={"create_ticket": "cascade"},
    )
    helpdesk_team_id = fields.Many2one(
        comodel_name=HELPDESK_TEAM_MODEL,
        string="Helpdesk Team",
        ondelete="set null",
    )

    @api.constrains("step_type", "sequence", "chatbot_script_id")
    def _check_create_ticket_after_email(self):
        self.mapped("chatbot_script_id")._ensure_email_precedes_ticket()

    def _prepare_ticket_values(self, discuss_channel, description) -> dict:
        self.ensure_one()
        visitor_partner = discuss_channel._resolve_visitor_partner()
        bot_messages = discuss_channel.sudo().chatbot_message_ids.sorted("id")
        first_free = ""
        for cmsg in bot_messages:
            if cmsg.script_step_id.step_type in ("free_input_single", "free_input_multi"):
                raw_reply = (cmsg.user_raw_answer or "").strip()
                if raw_reply:
                    first_free = html2plaintext(raw_reply).strip()[:100]
                    break
        email_reply = ""
        for cmsg in bot_messages:
            if cmsg.script_step_id.step_type == "question_email":
                candidate = html2plaintext(cmsg.user_raw_answer or "").strip()
                if candidate and "@" in candidate:
                    email_reply = candidate
        if email_reply and not visitor_partner:
            partner_env = self.env["res.partner"].sudo()
            visitor_partner = partner_env.search([("email", "=ilike", email_reply)], limit=1)
            if not visitor_partner:
                visitor_partner = partner_env.create({"name": email_reply, "email": email_reply})
        elif email_reply and visitor_partner and not visitor_partner.email:
            visitor_partner.sudo().write({"email": email_reply})

        fallback_name = (
            visitor_partner.display_name
            if visitor_partner
            else (self.chatbot_script_id.title or self.env._("Live Chat Ticket"))
        )
        team = self.helpdesk_team_id or self.env[HELPDESK_TEAM_MODEL].sudo().search(
            [("active", "=", True), ("use_website_helpdesk_livechat", "=", True)],
            order="sequence asc, id asc",
            limit=1,
        )
        medium = self.env.ref("utm.utm_medium_website", raise_if_not_found=False)
        source_env = self.env["utm.source"].sudo()
        source = self.env.ref(
            "im_livechat.utm_source_chatbot", raise_if_not_found=False
        ) or source_env.search([("name", "=", "Chatbot")], limit=1)
        if not source:
            source = source_env.create({"name": "Chatbot"})
        vals = {
            "name": first_free or fallback_name,
            "description": description,
            "team_id": team.id if team else False,
            "partner_id": visitor_partner.id if visitor_partner else False,
            "partner_email": email_reply or (visitor_partner.email if visitor_partner else False),
            "origin_channel_id": discuss_channel.id,
            "utm_reference": f"{self.chatbot_script_id._name},{self.chatbot_script_id.id}",
            "source_id": source.id,
        }
        if medium:
            vals["medium_id"] = medium.id
        return vals

    def _run_create_ticket_step(self, discuss_channel) -> dict:
        self.ensure_one()
        description = _render_channel_transcript(discuss_channel)
        vals = self._prepare_ticket_values(discuss_channel, description)
        ticket = self.env[HELPDESK_TICKET_MODEL].sudo().create(vals)
        msg_text = self.message or self.env._(
            "Your support ticket (#%s) is logged and queued for our team.",
            ticket.ticket_ref or ticket.id,
        )
        posted = discuss_channel._chatbot_post_message(self.chatbot_script_id, msg_text)
        return {"message": posted, "ticket": ticket}

    def _process_step(self, discuss_channel):
        self.ensure_one()
        if self.step_type == "create_ticket":
            return self._run_create_ticket_step(discuss_channel)
        return super()._process_step(discuss_channel)


class ResUsersHelpdeskLivechatStore(models.Model):
    _inherit = "res.users"

    def _store_init_global_fields(self, res: Store.FieldList):
        super()._store_init_global_fields(res)
        cids = self.env.companies.ids
        flag_domain = [
            ("active", "=", True),
            (LIVECHAT_FLAG_FIELD, "=", True),
            ("company_id", "in", cids),
        ]
        active = bool(self.env[HELPDESK_TEAM_MODEL].sudo().search_count(flag_domain, limit=1))
        can_create = self.has_group(HELPDESK_USER_GROUP)
        res.attr("helpdesk_livechat_active", active)
        res.attr("has_access_create_ticket", can_create)
