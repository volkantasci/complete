# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import heapq
import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _sanitize_alias_slug(name):
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "helpdesk").lower()).strip("-")
    return slug or "helpdesk"


class HelpdeskTeam(models.Model):
    _name = "helpdesk.team"
    _description = "Helpdesk Team"
    _inherit = ["mail.alias.mixin", "mail.thread", "rating.parent.mixin"]
    _order = "sequence, name"
    _rating_satisfaction_days = 7

    def _default_stage_ids(self):
        default_xmlids = (
            "helpdesk.stage_new",
            "helpdesk.stage_in_progress",
            "helpdesk.stage_solved",
            "helpdesk.stage_cancelled",
        )
        stages = self.env["helpdesk.stage"]
        for xmlid in default_xmlids:
            stage = self.env.ref(xmlid, raise_if_not_found=False)
            if stage and stage.active:
                stages |= stage
        if not stages:
            stages = self.env["helpdesk.stage"].search([], limit=4)
        if not stages and not self.env.context.get("install_mode"):
            stages = self.env["helpdesk.stage"].create({"name": _("New"), "sequence": 0})
        return [(6, 0, stages.ids)] if stages else []

    def _default_member_ids(self):
        user = self.env.user
        if user.active and not user.share and user.has_group("helpdesk.group_helpdesk_user"):
            return user
        return self.env["res.users"]

    def _default_domain_member_ids(self):
        return [
            ("all_group_ids", "in", [self.env.ref("helpdesk.group_helpdesk_user").id]),
            ("share", "=", False),
        ]

    name = fields.Char(string="Helpdesk Team", required=True, translate=True)
    description = fields.Html(string="About Team", translate=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    sequence = fields.Integer(string="Sequence", default=10)
    color = fields.Integer(string="Color Index", default=0)
    ticket_properties = fields.PropertiesDefinition(string="Ticket Properties")
    stage_ids = fields.Many2many(
        "helpdesk.stage",
        relation="team_stage_rel",
        column1="team_id",
        column2="stage_id",
        string="Stages",
        default=_default_stage_ids,
    )
    auto_assignment = fields.Boolean(string="Automatic Assignment", default=False)
    assign_method = fields.Selection(
        [
            ("randomly", "Each user is assigned an equal number of tickets"),
            ("balanced", "Each user has an equal number of open tickets"),
            ("tags", "Dispatch tickets based on tags"),
        ],
        string="Assignment Method",
        required=True,
        default="randomly",
    )
    member_ids = fields.Many2many(
        "res.users",
        string="Team Members",
        default=lambda self: self._default_member_ids(),
        domain=lambda self: self._default_domain_member_ids(),
    )
    privacy_visibility = fields.Selection(
        [
            ("invited_internal", "Invited internal users (private)"),
            ("internal", "All internal users (company)"),
            ("portal", "Invited portal users and all internal users (public)"),
        ],
        string="Visibility",
        required=True,
        default="portal",
    )
    privacy_visibility_warning = fields.Char(
        string="Visibility Warning",
        compute="_calc_privacy_visibility_warning",
    )
    access_instruction_message = fields.Char(
        string="Access Instruction",
        compute="_compute_access_instruction_message",
    )
    ticket_ids = fields.One2many("helpdesk.ticket", "team_id", string="Tickets")
    use_alias = fields.Boolean(string="Use Email Alias", default=True)
    has_external_mail_server = fields.Boolean(
        string="Has External Mail Server",
        compute="_compute_has_external_mail_server",
    )
    alias_email_from = fields.Char(
        string="Alias Reply-To",
        compute="_calc_alias_email_from",
    )
    allow_portal_ticket_closing = fields.Boolean(
        string="Closure by Customers",
        default=False,
    )
    use_sla = fields.Boolean(string="SLA Policies", default=True)
    resource_calendar_id = fields.Many2one(
        "resource.calendar",
        string="Working Hours",
        default=lambda self: self.env.company.resource_calendar_id,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )

    # Dashboard Counters
    open_ticket_count = fields.Integer(string="Open Tickets", compute="_compute_dashboard_counters")
    unassigned_tickets = fields.Integer(
        string="Unassigned Tickets", compute="_compute_dashboard_counters"
    )
    urgent_ticket = fields.Integer(string="Urgent Tickets", compute="_compute_dashboard_counters")
    sla_failed = fields.Integer(string="Failed SLA Tickets", compute="_compute_dashboard_counters")
    ticket_closed = fields.Integer(
        string="Tickets Closed (Last 7 Days)", compute="_compute_dashboard_counters"
    )
    success_rate = fields.Float(
        string="SLA Success Rate",
        compute="_compute_dashboard_counters",
        groups="helpdesk.group_use_sla",
    )
    sla_policy_count = fields.Integer(
        string="SLA Policy Count",
        compute="_calc_sla_policy_count",
    )

    # Auto-Close Settings
    auto_close_ticket = fields.Boolean(string="Automatic Closing", default=False)
    auto_close_day = fields.Integer(string="Days of Inactivity", default=7)
    from_stage_ids = fields.Many2many(
        "helpdesk.stage",
        relation="team_stage_auto_close_from_rel",
        column1="team_id",
        column2="stage_id",
        string="In Stages",
        domain="[('id', 'in', stage_ids)]",
    )
    to_stage_id = fields.Many2one(
        "helpdesk.stage",
        string="Move to Stage",
        compute="_compute_to_stage_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', stage_ids)]",
    )
    auto_close_ticket_reminder = fields.Boolean(string="Auto-Close Reminder", default=True)
    auto_close_reminder_delay = fields.Integer(string="Reminder Days Before Closure", default=2)
    reminder_email_template_id = fields.Many2one(
        "mail.template",
        string="Email Template",
        domain="[('model', '=', 'helpdesk.ticket')]",
        default=lambda self: self.env.ref(
            "helpdesk.auto_close_reminder_email_template", raise_if_not_found=False
        ),
    )

    # Optional Bridge Toggles (DB/API compatibility for future bridge slices)
    use_website_helpdesk_form = fields.Boolean(string="Website Form")
    use_website_helpdesk_livechat = fields.Boolean(string="Live Chat")
    use_website_helpdesk_knowledge = fields.Boolean(string="Knowledge Base")
    use_website_helpdesk_forum = fields.Boolean(string="Community Forum")
    use_website_helpdesk_slides = fields.Boolean(string="eLearning")
    show_knowledge_base = fields.Boolean(string="Show Knowledge Base")
    use_helpdesk_timesheet = fields.Boolean(string="Timesheets")
    use_helpdesk_sale_timesheet = fields.Boolean(string="Time Billing")
    use_credit_notes = fields.Boolean(string="Refunds")
    use_coupons = fields.Boolean(string="Coupons")
    use_giftcards = fields.Boolean(string="Gift Cards")
    use_fsm = fields.Boolean(string="Field Service")
    use_product_returns = fields.Boolean(string="Returns")
    use_product_replacements = fields.Boolean(string="Replacements")
    use_product_repairs = fields.Boolean(string="Repairs")
    use_twitter = fields.Boolean(string="Social Channels")

    @api.depends("name", "company_id")
    def _compute_display_name(self):
        multi_company = len(self.env.companies) > 1
        for team in self:
            if multi_company and team.name == "Customer Care" and team.company_id:
                team.display_name = f"{team.name} - {team.company_id.name}"
            else:
                team.display_name = team.name or ""

    @api.depends("privacy_visibility")
    def _compute_access_instruction_message(self):
        messages = {
            "invited_internal": _(
                "Only invited internal followers can view this team and its tickets."
            ),
            "internal": _(
                "All internal company staff can view this team and collaborate on tickets."
            ),
            "portal": _(
                "Internal staff can view all tickets, and invited customers can track their own "
                "tickets through the customer portal."
            ),
        }
        for team in self:
            team.access_instruction_message = messages.get(team.privacy_visibility, "")

    @api.depends("privacy_visibility")
    def _calc_privacy_visibility_warning(self):
        for team in self:
            if not team._origin:
                team.privacy_visibility_warning = ""
            elif (
                team._origin.privacy_visibility == "portal" and team.privacy_visibility != "portal"
            ):
                team.privacy_visibility_warning = _(
                    "Switching away from public visibility removes portal customers as "
                    "followers from this team and all of its tickets."
                )
            elif (
                team._origin.privacy_visibility != "portal" and team.privacy_visibility == "portal"
            ):
                team.privacy_visibility_warning = _(
                    "Enabling public visibility subscribes each ticket's customer as a "
                    "follower so they can access it in the portal."
                )
            else:
                team.privacy_visibility_warning = ""

    def _compute_has_external_mail_server(self):
        has_ext = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_bool("base_setup.default_external_email_server")
        )
        for team in self:
            team.has_external_mail_server = has_ext

    @api.depends("alias_name", "alias_domain_id")
    def _calc_alias_email_from(self):
        for team in self:
            if team.alias_name and team.alias_domain:
                team.alias_email_from = f"{team.alias_name}@{team.alias_domain}"
            else:
                team.alias_email_from = False

    @api.depends("stage_ids", "stage_ids.fold")
    def _compute_to_stage_id(self):
        for team in self:
            if not team.to_stage_id or team.to_stage_id not in team.stage_ids:
                team.to_stage_id = team._get_closing_stage()

    @api.onchange("use_alias")
    def _on_toggle_use_alias(self):
        if not self.use_alias:
            self.alias_name = False

    @api.onchange("auto_close_day", "auto_close_reminder_delay")
    def _onchange_auto_close_days(self):
        if self.auto_close_day < 0:
            self.auto_close_day = 0
        if self.auto_close_reminder_delay < 0:
            self.auto_close_reminder_delay = 0

    @api.onchange("auto_close_ticket", "auto_close_ticket_reminder")
    def _onchange_auto_close_reminder(self):
        if self.auto_close_ticket and self.auto_close_ticket_reminder:
            if not self.reminder_email_template_id:
                self.reminder_email_template_id = self.env.ref(
                    "helpdesk.auto_close_reminder_email_template",
                    raise_if_not_found=False,
                )

    @api.constrains(
        "auto_close_ticket",
        "auto_close_ticket_reminder",
        "auto_close_day",
        "auto_close_reminder_delay",
    )
    def _validate_auto_close_reminder_delay(self):
        for team in self:
            if (
                team.auto_close_ticket
                and team.auto_close_ticket_reminder
                and team.auto_close_day > 0
                and team.auto_close_reminder_delay >= team.auto_close_day
            ):
                raise ValidationError(
                    _(
                        "The reminder delay must be shorter than the inactivity closing period. "
                        "Increase the closing days or lower the reminder delay."
                    )
                )

    @api.constrains("stage_ids", "from_stage_ids", "to_stage_id")
    def _check_auto_close_stages(self):
        for team in self:
            if team.to_stage_id and team.stage_ids and team.to_stage_id not in team.stage_ids:
                raise ValidationError(
                    _("The automatic closing target stage must belong to this team's stages.")
                )
            invalid_from = team.from_stage_ids - team.stage_ids
            if invalid_from and team.stage_ids:
                raise ValidationError(
                    _("Automatic closing source stages must belong to this team's stages.")
                )

    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values["alias_model_id"] = self.env["ir.model"]._get_id("helpdesk.ticket")
        if self.id:
            values["alias_defaults"] = {"team_id": self.id}
            values["alias_parent_thread_id"] = self.id
        return values

    def _get_closing_stage(self):
        self.ensure_one()
        stages = self.stage_ids.sorted(key=lambda s: (s.sequence, s.id))
        folded = stages.filtered("fold")
        if folded:
            return folded[0]
        return stages[-1] if stages else self.env["helpdesk.stage"]

    def _determine_stage(self):
        result = {}
        for team in self:
            stages = team.stage_ids.sorted(key=lambda s: (s.sequence, s.id))
            result[team.id] = stages[0] if stages else self.env["helpdesk.stage"]
        return result

    def _determine_user_to_assign(self):
        result = {}
        Ticket = self.env["helpdesk.ticket"].sudo()
        for team in self:
            if not team.auto_assignment or team.assign_method == "tags":
                result[team.id] = self.env["res.users"]
                continue
            members = team.member_ids.filtered("active")
            if not members:
                result[team.id] = self.env["res.users"]
                continue
            tiers = members._get_working_users_per_first_working_day()
            eligible = tiers[0] if tiers else members
            if team.assign_method == "randomly":
                last_ticket = Ticket.search(
                    [("team_id", "=", team.id), ("user_id", "in", eligible.ids)],
                    order="create_date desc, id desc",
                    limit=1,
                )
                ordered_ids = sorted(eligible.ids)
                if last_ticket and last_ticket.user_id.id in ordered_ids:
                    idx = ordered_ids.index(last_ticket.user_id.id)
                    next_id = ordered_ids[(idx + 1) % len(ordered_ids)]
                else:
                    next_id = ordered_ids[0]
                result[team.id] = self.env["res.users"].browse(next_id)
            elif team.assign_method == "balanced":
                grouped = Ticket._read_group(
                    [
                        ("team_id", "=", team.id),
                        ("user_id", "in", eligible.ids),
                        ("stage_id.fold", "=", False),
                    ],
                    ["user_id"],
                    ["__count"],
                )
                counts = {u.id: c for u, c in grouped}
                heap = [(counts.get(uid, 0), uid) for uid in sorted(eligible.ids)]
                heapq.heapify(heap)
                _cnt, chosen_id = heapq.heappop(heap)
                result[team.id] = self.env["res.users"].browse(chosen_id)
            else:
                result[team.id] = self.env["res.users"]
        return result

    def _compute_dashboard_counters(self):
        Ticket = self.env["helpdesk.ticket"]
        if not self.ids:
            return
        open_dom = [("team_id", "in", self.ids), ("stage_id.fold", "=", False)]
        open_map = {t.id: cnt for t, cnt in Ticket._read_group(open_dom, ["team_id"], ["__count"])}
        unassigned_map = {
            t.id: cnt
            for t, cnt in Ticket._read_group(
                open_dom + [("user_id", "=", False)], ["team_id"], ["__count"]
            )
        }
        urgent_map = {
            t.id: cnt
            for t, cnt in Ticket._read_group(
                open_dom + [("priority", "=", "3")], ["team_id"], ["__count"]
            )
        }
        sla_fail_map = {
            t.id: cnt
            for t, cnt in Ticket._read_group(
                open_dom + [("sla_fail", "=", True)], ["team_id"], ["__count"]
            )
        }

        today_dt = fields.Datetime.to_datetime(fields.Date.context_today(self))
        seven_days_ago = today_dt - timedelta(days=7)
        closed_dom = [
            ("team_id", "in", self.ids),
            ("close_date", ">=", seven_days_ago),
            ("close_date", "<", today_dt),
        ]
        closed_map = {
            t.id: cnt for t, cnt in Ticket._read_group(closed_dom, ["team_id"], ["__count"])
        }
        closed_sla_total_map = {
            t.id: cnt
            for t, cnt in Ticket._read_group(
                closed_dom + [("sla_status_ids", "!=", False)], ["team_id"], ["__count"]
            )
        }
        closed_sla_fail_map = {
            t.id: cnt
            for t, cnt in Ticket._read_group(
                closed_dom + [("sla_status_ids", "!=", False), ("sla_fail", "=", True)],
                ["team_id"],
                ["__count"],
            )
        }

        for team in self:
            team.open_ticket_count = open_map.get(team.id, 0)
            team.unassigned_tickets = unassigned_map.get(team.id, 0)
            team.urgent_ticket = urgent_map.get(team.id, 0)
            team.sla_failed = sla_fail_map.get(team.id, 0)
            team.ticket_closed = closed_map.get(team.id, 0)
            total_sla = closed_sla_total_map.get(team.id, 0)
            if team.use_sla and total_sla > 0:
                failed = closed_sla_fail_map.get(team.id, 0)
                team.success_rate = round(((total_sla - failed) * 100.0) / total_sla, 2)
            else:
                team.success_rate = -1.0

    def _calc_sla_policy_count(self):
        grouped = self.env["helpdesk.sla"]._read_group(
            [("team_id", "in", self.ids)], ["team_id"], ["__count"]
        )
        counts = {t.id: c for t, c in grouped}
        for team in self:
            team.sla_policy_count = counts.get(team.id, 0)

    def _sync_feature_groups(self):
        user_group = self.env.ref("helpdesk.group_helpdesk_user", raise_if_not_found=False)
        sla_group = self.env.ref("helpdesk.group_use_sla", raise_if_not_found=False)
        auto_group = self.env.ref("helpdesk.group_auto_assignment", raise_if_not_found=False)
        if not user_group:
            return
        any_sla = bool(self.sudo().search_count([("use_sla", "=", True), ("active", "=", True)]))
        any_auto = bool(
            self.sudo().search_count([("auto_assignment", "=", True), ("active", "=", True)])
        )
        if sla_group:
            if any_sla and sla_group not in user_group.implied_ids:
                user_group.sudo().write({"implied_ids": [(4, sla_group.id)]})
            elif not any_sla and sla_group in user_group.implied_ids:
                user_group.sudo().write({"implied_ids": [(3, sla_group.id)]})
                sla_group.sudo().write({"user_ids": [(5, 0, 0)]})
        if auto_group:
            if any_auto and auto_group not in user_group.implied_ids:
                user_group.sudo().write({"implied_ids": [(4, auto_group.id)]})
            elif not any_auto and auto_group in user_group.implied_ids:
                user_group.sudo().write({"implied_ids": [(3, auto_group.id)]})
                auto_group.sudo().write({"user_ids": [(5, 0, 0)]})

    def _get_helpdesk_user_group(self):
        return self.env.ref("helpdesk.group_helpdesk_user", raise_if_not_found=False)

    def _get_field_check_method(self) -> dict:
        """Extension map returning {team_field: checker_method_name} for dynamic feature groups."""
        return {}

    @api.constrains("use_website_helpdesk_form", "privacy_visibility")
    def _check_website_form_portal_visibility(self):
        for team in self:
            if team.use_website_helpdesk_form and team.privacy_visibility != "portal":
                raise ValidationError(
                    _("Teams accepting tickets from a website form must use portal visibility.")
                )

    def _update_cron(self):
        cron = self.env.ref("helpdesk.ir_cron_auto_close_ticket", raise_if_not_found=False)
        if not cron:
            return
        active_auto = bool(
            self.sudo().search_count(
                [
                    ("active", "=", True),
                    ("auto_close_ticket", "=", True),
                    ("auto_close_day", ">", 0),
                ]
            )
        )
        if cron.active != active_auto:
            cron.sudo().write({"active": active_auto})

    def _change_privacy_visibility(self, new_visibility):
        for team in self:
            if new_visibility == "portal":
                for ticket in team.ticket_ids.sudo():
                    if ticket.partner_id:
                        ticket.message_subscribe(partner_ids=[ticket.partner_id.id])
            else:
                portal_partners = team.message_partner_ids.filtered(
                    lambda p: p.user_ids and all(u.share for u in p.user_ids)
                )
                if portal_partners:
                    team.sudo().message_unsubscribe(partner_ids=portal_partners.ids)
                team.ticket_ids.sudo()._unsubscribe_portal_users()

    @api.model
    def check_features_enabled(self):
        return {
            "use_sla": bool(
                self.sudo().search_count([("use_sla", "=", True), ("active", "=", True)])
            ),
            "auto_assignment": bool(
                self.sudo().search_count([("auto_assignment", "=", True), ("active", "=", True)])
            ),
        }

    @api.model
    def check_modules_to_install(self):
        return False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("auto_close_day", 0) < 0:
                vals["auto_close_day"] = 0
            if vals.get("auto_close_reminder_delay", 0) < 0:
                vals["auto_close_reminder_delay"] = 0
            if vals.get("use_alias", True) and not vals.get("alias_name"):
                base_slug = _sanitize_alias_slug(vals.get("name"))
                candidate = base_slug
                suffix = 2
                Alias = self.env["mail.alias"].sudo()
                while Alias.search_count([("alias_name", "=", candidate)]):
                    candidate = f"{base_slug}-{suffix}"
                    suffix += 1
                vals["alias_name"] = candidate
        teams = super().create(vals_list)
        teams._sync_feature_groups()
        teams._update_cron()
        extra_checks = self._get_field_check_method()
        if extra_checks:
            for checker_name in extra_checks.values():
                checker = getattr(self, checker_name, None)
                if checker:
                    checker()
        return teams

    def write(self, vals):
        if "auto_close_day" in vals and vals["auto_close_day"] < 0:
            vals["auto_close_day"] = 0
        if "auto_close_reminder_delay" in vals and vals["auto_close_reminder_delay"] < 0:
            vals["auto_close_reminder_delay"] = 0
        prev_visibility = {team.id: team.privacy_visibility for team in self}
        prev_sla = {team.id: team.use_sla for team in self}
        if vals.get("use_alias") is False:
            vals["alias_name"] = False

        res = super().write(vals)

        if "active" in vals:
            self.env["helpdesk.ticket"].with_context(active_test=False).sudo().search(
                [("team_id", "in", self.ids)]
            ).write({"active": vals["active"]})

        if "privacy_visibility" in vals:
            for team in self:
                if prev_visibility[team.id] != team.privacy_visibility:
                    team._change_privacy_visibility(team.privacy_visibility)

        if "use_sla" in vals:
            SLA = self.env["helpdesk.sla"].with_context(active_test=False).sudo()
            for team in self:
                if prev_sla[team.id] != team.use_sla:
                    SLA.search([("team_id", "=", team.id)]).write({"active": team.use_sla})
                    if team.use_sla:
                        team.ticket_ids.sudo()._sla_apply(keep_reached=True)

        extra_checks = self._get_field_check_method()
        watched = {"use_sla", "auto_assignment", "active"} | set(extra_checks)
        if watched.intersection(vals):
            self._sync_feature_groups()
            for field_name, checker_name in extra_checks.items():
                if field_name in vals or "active" in vals:
                    checker = getattr(self, checker_name, None)
                    if checker:
                        checker()
        if {"auto_close_ticket", "auto_close_day", "active"}.intersection(vals):
            self._update_cron()
        return res

    @api.model
    def _cron_auto_close_tickets(self):
        today = fields.Date.context_today(self)
        teams = self.sudo().search(
            [
                ("active", "=", True),
                ("auto_close_ticket", "=", True),
                ("auto_close_day", ">", 0),
                ("to_stage_id", "!=", False),
            ]
        )
        Ticket = self.env["helpdesk.ticket"].sudo()
        for team in teams:
            base_dom = [
                ("team_id", "=", team.id),
                ("active", "=", True),
                ("stage_id.fold", "=", False),
            ]
            if team.from_stage_ids:
                base_dom.append(("stage_id", "in", team.from_stage_ids.ids))

            close_cutoff = datetime.combine(
                today - timedelta(days=team.auto_close_day), time(23, 59, 59)
            )
            to_close = Ticket.search(base_dom + [("write_date", "<=", close_cutoff)])
            if to_close:
                to_close.write({"stage_id": team.to_stage_id.id})

            if (
                team.auto_close_ticket_reminder
                and team.reminder_email_template_id
                and 0 < team.auto_close_reminder_delay < team.auto_close_day
            ):
                rem_day = today - timedelta(
                    days=(team.auto_close_day - team.auto_close_reminder_delay)
                )
                rem_start = datetime.combine(rem_day, time(0, 0, 0))
                rem_end = datetime.combine(rem_day, time(23, 59, 59))
                to_remind = Ticket.search(
                    base_dom
                    + [
                        ("write_date", ">=", rem_start),
                        ("write_date", "<=", rem_end),
                        ("id", "not in", to_close.ids),
                    ]
                )
                for ticket in to_remind:
                    if ticket.partner_email or ticket.partner_id.email:
                        team.reminder_email_template_id.send_mail(ticket.id, force_send=False)

    @api.model
    def retrieve_dashboard(self):
        user = self.env.user
        Ticket = self.env["helpdesk.ticket"]
        show_sla = user.has_group("helpdesk.group_use_sla")
        show_demo = Ticket.sudo().search_count([]) == 0

        if show_demo:
            return {
                "show_demo": True,
                "helpdesk_target_closed": user.helpdesk_target_closed or 1,
                "helpdesk_target_rating": user.helpdesk_target_rating or 4.5,
                "helpdesk_target_success": user.helpdesk_target_success or 85.0,
                "my_all": {"count": 11, "hours": 3.08, "failed": 2},
                "my_high": {"count": 1, "hours": 0.0, "failed": 0},
                "my_urgent": {"count": 6, "hours": 5.67, "failed": 0},
                "today": {"count": 4, "rating": 4.3, "success": 66.67},
                "7days": {"count": 5, "rating": 4.3, "success": 66.67},
                "helpdesk_sla_enable": show_sla,
                "show_sla": show_sla,
            }

        tz_name = user.tz or "UTC"
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("UTC")
        now_local = datetime.now(tz)
        today_local_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        today_utc = today_local_start.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        week_utc = (
            (today_local_start - timedelta(days=6)).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        )

        my_open = Ticket.search([("user_id", "=", user.id), ("stage_id.fold", "=", False)])

        def _bucket(recs):
            count = len(recs)
            hours = round(sum(recs.mapped("open_hours")) / count, 2) if count else 0.0
            failed = len(recs.filtered("sla_fail")) if show_sla else 0
            return {"count": count, "hours": hours, "failed": failed}

        my_high = my_open.filtered(lambda t: t.priority == "2")
        my_urgent = my_open.filtered(lambda t: t.priority == "3")

        def _perf(since_dt):
            closed = Ticket.search([("user_id", "=", user.id), ("close_date", ">=", since_dt)])
            closed_count = len(closed)
            sla_tickets = closed.filtered("sla_status_ids") if show_sla else Ticket
            if sla_tickets:
                failed = len(sla_tickets.filtered("sla_fail"))
                success = round(((len(sla_tickets) - failed) * 100.0) / len(sla_tickets), 2)
            else:
                success = -1.0
            ratings = (
                self.env["rating.rating"]
                .sudo()
                .search(
                    [
                        ("res_model", "=", "helpdesk.ticket"),
                        ("consumed", "=", True),
                        ("rated_partner_id", "=", user.partner_id.id),
                        ("write_date", ">=", since_dt),
                        ("rating", ">=", 1),
                    ]
                )
            )
            avg_rating = round(sum(ratings.mapped("rating")) / len(ratings), 1) if ratings else 0.0
            return {
                "count": closed_count,
                "rating": avg_rating,
                "success": success,
                "has_sla": bool(sla_tickets),
                "has_rating": bool(ratings),
            }

        return {
            "show_demo": False,
            "helpdesk_target_closed": user.helpdesk_target_closed or 1,
            "helpdesk_target_rating": user.helpdesk_target_rating or 4.5,
            "helpdesk_target_success": user.helpdesk_target_success or 85.0,
            "my_all": _bucket(my_open),
            "my_high": _bucket(my_high),
            "my_urgent": _bucket(my_urgent),
            "today": _perf(today_utc),
            "7days": _perf(week_utc),
            "helpdesk_sla_enable": show_sla,
            "show_sla": show_sla,
        }

    # --- Dashboard & Team Card Actions ---

    def _team_ticket_action(self, extra_context=None, extra_domain=None):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_team"
        )
        ctx = {
            "default_team_id": self.id,
        }
        if extra_context:
            ctx.update(extra_context)
        action["context"] = ctx
        action["display_name"] = self.name
        domain = [("team_id", "=", self.id)]
        if extra_domain:
            domain += list(extra_domain)
        action["domain"] = domain
        return action

    def action_view_ticket(self):
        return self._team_ticket_action()

    def action_view_open_ticket(self):
        return self._team_ticket_action(extra_context={"search_default_is_open": 1})

    def action_view_open_ticket_view(self):
        return self.action_view_open_ticket()

    def action_view_unassigned(self):
        return self._team_ticket_action(
            extra_context={"search_default_is_open": 1, "search_default_unassigned": 1}
        )

    def action_view_urgent(self):
        return self._team_ticket_action(
            extra_context={"search_default_is_open": 1, "search_default_urgent": 1}
        )

    def action_view_sla_failed(self):
        return self._team_ticket_action(
            extra_context={"search_default_is_open": 1, "search_default_sla_failed": 1}
        )

    def action_view_closed_ticket(self):
        today_dt = fields.Datetime.to_datetime(fields.Date.context_today(self))
        seven_days_ago = today_dt - timedelta(days=7)
        return self._team_ticket_action(
            extra_domain=[
                ("close_date", ">=", fields.Datetime.to_string(seven_days_ago)),
                ("close_date", "<", fields.Datetime.to_string(today_dt)),
            ]
        )

    def action_view_success_rate(self):
        today_dt = fields.Datetime.to_datetime(fields.Date.context_today(self))
        seven_days_ago = today_dt - timedelta(days=7)
        return self._team_ticket_action(
            extra_domain=[
                ("sla_status_ids", "!=", False),
                ("close_date", ">=", fields.Datetime.to_string(seven_days_ago)),
                ("close_date", "<", fields.Datetime.to_string(today_dt)),
            ]
        )

    def action_view_sla_policy(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("helpdesk.helpdesk_sla_action")
        action["domain"] = [("team_id", "=", self.id)]
        action["context"] = {"default_team_id": self.id}
        return action

    def action_view_team_stages(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("helpdesk.helpdesk_stage_action")
        action["domain"] = [("team_ids", "in", [self.id])]
        action["context"] = {"default_team_id": self.id}
        return action

    def action_view_tag_assignments(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_tag_assignment_action"
        )
        action["domain"] = [("team_id", "=", self.id)]
        action["context"] = {"default_team_id": self.id}
        return action

    def action_view_customer_satisfaction(self):
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.rating_rating_action_helpdesk"
        )
        if self:
            action["domain"] = [
                ("res_model", "=", "helpdesk.ticket"),
                ("consumed", "=", True),
                ("parent_res_model", "=", "helpdesk.team"),
                ("parent_res_id", "in", self.ids),
            ]
        return action

    def action_view_team_rating(self):
        return self.action_view_customer_satisfaction()

    @api.model
    def action_view_rating_today(self):
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.rating_rating_action_helpdesk"
        )
        tz_name = self.env.user.tz or "UTC"
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("UTC")
        today_utc = (
            datetime.now(tz)
            .replace(hour=0, minute=0, second=0, microsecond=0)
            .astimezone(ZoneInfo("UTC"))
            .replace(tzinfo=None)
        )
        action["domain"] = [
            ("res_model", "=", "helpdesk.ticket"),
            ("consumed", "=", True),
            ("rated_partner_id", "=", self.env.user.partner_id.id),
            ("write_date", ">=", fields.Datetime.to_string(today_utc)),
        ]
        return action

    @api.model
    def action_view_rating_7days(self):
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.rating_rating_action_helpdesk"
        )
        tz_name = self.env.user.tz or "UTC"
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("UTC")
        week_utc = (
            (
                datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
                - timedelta(days=6)
            )
            .astimezone(ZoneInfo("UTC"))
            .replace(tzinfo=None)
        )
        action["domain"] = [
            ("res_model", "=", "helpdesk.ticket"),
            ("consumed", "=", True),
            ("rated_partner_id", "=", self.env.user.partner_id.id),
            ("write_date", ">=", fields.Datetime.to_string(week_utc)),
        ]
        return action

    def action_view_tickets_analysis(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_analysis_action"
        )
        action["context"] = {
            "search_default_team_id": self.id,
            "default_team_id": self.id,
        }
        return action

    def action_view_sla_analysis(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_sla_report_action"
        )
        action["context"] = {
            "search_default_team_id": self.id,
            "default_team_id": self.id,
        }
        return action
