# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CompleteSocialPost(models.Model):
    _name = "social.post"
    _description = "Social Post"
    _inherit = ["mail.thread", "mail.activity.mixin", "social.post.template"]
    _order = "create_date desc, id desc"

    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("scheduled", "Scheduled"),
            ("posting", "Posting"),
            ("posted", "Posted"),
        ],
        string="Status",
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    has_post_errors = fields.Boolean(
        string="Has Post Errors",
        compute="_calc_has_post_errors",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    account_allowed_ids = fields.Many2many(
        "social.account",
        string="Allowed Accounts",
        compute="_calc_account_allowed_ids",
    )
    account_ids = fields.Many2many(
        comodel_name="social.account",
        relation="social_post_account_rel",
        column1="post_id",
        column2="account_id",
        string="Social Accounts",
        compute="_calc_account_ids",
        store=True,
        readonly=False,
    )
    media_ids = fields.Many2many(
        "social.media",
        "social_post_media_rel",
        "post_id",
        "media_id",
        string="Medias",
        compute="_calc_media_ids",
        store=True,
    )
    live_post_ids = fields.One2many(
        "social.live.post",
        "post_id",
        string="Live Posts",
        readonly=True,
    )
    live_posts_by_media = fields.Char(
        string="Live Posts by Media",
        compute="_calc_live_posts_by_media",
    )

    scheduled_date = fields.Datetime("Post On", copy=False)
    sandbox_community_scheduled_date = fields.Datetime("Community Page Post On", copy=False)
    sandbox_microblog_scheduled_date = fields.Datetime("Microblog Post On", copy=False)
    sandbox_network_scheduled_date = fields.Datetime("Pro Network Post On", copy=False)
    sandbox_gallery_scheduled_date = fields.Datetime("Photo Gallery Post On", copy=False)

    has_scheduled_date = fields.Boolean(
        string="Has Scheduled Date",
        compute="_calc_has_scheduled_date",
    )
    published_date = fields.Datetime("Published Date", readonly=True, copy=False)
    min_calendar_date = fields.Datetime(
        "Calendar Start",
        compute="_calc_calendar_dates",
        store=True,
        readonly=False,
    )
    max_calendar_date = fields.Datetime(
        "Calendar End",
        compute="_calc_calendar_dates",
        store=True,
        readonly=False,
    )
    is_hatched = fields.Boolean(
        "Hatched in Calendar",
        compute="_calc_is_hatched",
    )
    utm_campaign_id = fields.Many2one(
        comodel_name="utm.campaign",
        string="Campaign",
        domain=[("is_auto_campaign", "=", False)],
        ondelete="set null",
        index="btree_not_null",
    )

    # Statistics
    stream_posts_count = fields.Integer(
        string="Feed Posts",
        compute="_calc_stream_posts_count",
    )
    likes_count = fields.Integer("Likes", compute="_calc_engagement_stats")
    comments_count = fields.Integer("Comments", compute="_calc_engagement_stats")
    shares_count = fields.Integer("Shares", compute="_calc_engagement_stats")
    click_count = fields.Integer("Clicks", compute="_calc_click_count")
    has_posting_without_schedule = fields.Boolean(
        compute="_calc_has_posting_without_schedule",
    )

    # Override M2m image tables so social.post has dedicated join tables
    image_ids = fields.Many2many(
        "social.post.image",
        "social_post_image_rel",
        "post_id",
        "image_id",
        string="Attach Images",
        bypass_search_access=True,
    )
    sandbox_community_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_community_img_rel",
        "post_id",
        "image_id",
        string="Community Page Images",
        bypass_search_access=True,
    )
    sandbox_microblog_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_microblog_img_rel",
        "post_id",
        "image_id",
        string="Microblog Images",
        bypass_search_access=True,
    )
    sandbox_network_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_network_img_rel",
        "post_id",
        "image_id",
        string="Pro Network Images",
        bypass_search_access=True,
    )
    sandbox_gallery_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_gallery_img_rel",
        "post_id",
        "image_id",
        string="Photo Gallery Images",
        bypass_search_access=True,
    )

    @api.model
    def _scheduled_date_fields(self) -> dict:
        return {
            "sandbox_community": "sandbox_community_scheduled_date",
            "sandbox_microblog": "sandbox_microblog_scheduled_date",
            "sandbox_network": "sandbox_network_scheduled_date",
            "sandbox_gallery": "sandbox_gallery_scheduled_date",
        }

    def _get_company_domain(self) -> list:
        self.ensure_one()
        if self.company_id:
            return ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)]
        return []

    @api.depends("company_id")
    def _calc_account_allowed_ids(self) -> None:
        Account = self.env["social.account"]
        for post in self:
            post.account_allowed_ids = Account.search(post._get_company_domain())

    @api.depends("company_id")
    def _calc_account_ids(self) -> None:
        Account = self.env["social.account"]
        for post in self:
            allowed = Account.search(post._get_company_domain())
            if not post.account_ids and post.state == "draft" and 0 < len(allowed) <= 3:
                post.account_ids = allowed

    @api.depends("account_allowed_ids")
    def _calc_has_active_accounts(self) -> None:
        for post in self:
            post.has_active_accounts = len(post.account_allowed_ids) > 0

    @api.depends("account_ids", "account_ids.media_id")
    def _calc_media_ids(self) -> None:
        for post in self:
            accounts = post.with_context(active_test=False).account_ids
            post.media_ids = accounts.mapped("media_id")

    @api.depends("live_post_ids.state")
    def _calc_has_post_errors(self) -> None:
        for post in self:
            post.has_post_errors = any(lp.state == "failed" for lp in post.live_post_ids)

    @api.depends("state", "live_post_ids.state", "live_post_ids.scheduled_date")
    def _calc_has_posting_without_schedule(self) -> None:
        for post in self:
            post.has_posting_without_schedule = post.state == "posting" and not any(
                lp.state == "posting" and lp.scheduled_date for lp in post.live_post_ids
            )

    @api.depends("live_post_ids.account_id", "live_post_ids.media_id")
    def _calc_live_posts_by_media(self) -> None:
        for post in self:
            grouped = {}
            for lp in post.live_post_ids:
                key = str(lp.media_id.id)
                grouped.setdefault(key, []).append(lp.account_id.display_name)
            post.live_posts_by_media = json.dumps(grouped)

    @api.depends(
        "is_split_per_media",
        "scheduled_date",
        "account_ids.media_id.media_type",
        "sandbox_community_scheduled_date",
        "sandbox_microblog_scheduled_date",
        "sandbox_network_scheduled_date",
        "sandbox_gallery_scheduled_date",
    )
    def _calc_has_scheduled_date(self) -> None:
        for post in self:
            dates = post._get_scheduled_date_per_accounts()
            if dates:
                post.has_scheduled_date = any(bool(dt) for dt in dates.values())
            else:
                post.has_scheduled_date = bool(post.scheduled_date)

    @api.depends(
        "is_split_per_media",
        "scheduled_date",
        "published_date",
        "account_ids.media_id.media_type",
        "sandbox_community_scheduled_date",
        "sandbox_microblog_scheduled_date",
        "sandbox_network_scheduled_date",
        "sandbox_gallery_scheduled_date",
    )
    def _calc_calendar_dates(self) -> None:
        for post in self:
            per_account = post._get_scheduled_date_per_accounts()
            candidate_dates = [dt for dt in per_account.values() if dt]
            if post.published_date and (
                not candidate_dates or any(dt is False for dt in per_account.values())
            ):
                candidate_dates.append(post.published_date)
            if not candidate_dates and post.scheduled_date:
                candidate_dates.append(post.scheduled_date)
            if candidate_dates:
                post.min_calendar_date = min(candidate_dates)
                post.max_calendar_date = max(candidate_dates)
            else:
                post.min_calendar_date = False
                post.max_calendar_date = False

    @api.depends("state")
    def _calc_is_hatched(self) -> None:
        for post in self:
            post.is_hatched = post.state == "draft"

    @api.depends("display_message", "state")
    def _compute_display_name(self):
        for post in self:
            post.display_name = self._prepare_post_name(post.display_message, state=post.state)

    @api.model
    def _prepare_post_name(self, message, state=False) -> str:
        clean = " ".join((message or "").replace("\r", " ").replace("\n", " ").split())
        if not clean:
            title = _("Post")
        elif len(clean) >= 64:
            title = f"{clean[:60]}..."
        else:
            title = clean
        if state == "draft":
            return _("%(title)s (Draft)", title=title)
        return title

    @api.depends(
        "live_post_ids.likes_count",
        "live_post_ids.comments_count",
        "live_post_ids.shares_count",
    )
    def _calc_engagement_stats(self) -> None:
        for post in self:
            post.likes_count = sum(post.live_post_ids.mapped("likes_count"))
            post.comments_count = sum(post.live_post_ids.mapped("comments_count"))
            post.shares_count = sum(post.live_post_ids.mapped("shares_count"))

    def _get_stream_post_domain(self) -> list:
        self.ensure_one()
        return [("live_post_id", "in", self.live_post_ids.ids)]

    def _calc_stream_posts_count(self) -> None:
        StreamPost = self.env["social.stream.post"]
        for post in self:
            if post.live_post_ids:
                post.stream_posts_count = StreamPost.search_count(post._get_stream_post_domain())
            else:
                post.stream_posts_count = 0

    def _calc_click_count(self) -> None:
        Click = self.env["link.tracker.click"].sudo()
        refs = [f"social.post,{post.id}" for post in self if post.id]
        counts_by_ref = {}
        if refs:
            links = self.env["link.tracker"].sudo().search([("utm_reference", "in", refs)])
            link_to_ref = {
                link.id: f"{link.utm_reference._name},{link.utm_reference.id}"
                for link in links
                if link.utm_reference
            }
            if link_to_ref:
                grouped = Click._read_group(
                    [("link_id", "in", list(link_to_ref.keys()))],
                    ["link_id"],
                    ["__count"],
                )
                for link, count in grouped:
                    ref = link_to_ref.get(link.id)
                    if ref:
                        counts_by_ref[ref] = counts_by_ref.get(ref, 0) + count
        for post in self:
            post.click_count = counts_by_ref.get(f"social.post,{post.id}", 0)

    def _get_scheduled_date_per_accounts(self) -> dict:
        self.ensure_one()
        sched_fields = self._scheduled_date_fields()
        result = {}
        for account in self.account_ids:
            if self.is_split_per_media:
                fname = sched_fields.get(account.media_type)
                dt = self[fname] if fname else self.scheduled_date
            else:
                dt = self.scheduled_date
            result[account] = dt or False
        return result

    @api.constrains("account_ids", "company_id")
    def _check_account_company(self):
        for post in self:
            if not post.company_id:
                continue
            company = post.company_id
            mismatched = post.account_ids.filtered(
                lambda acc, comp=company: acc.company_id and acc.company_id != comp
            )
            if mismatched:
                raise ValidationError(mismatched._get_multi_company_error_message())

    def action_split_per_media(self):
        for post in self:
            if post.scheduled_date:
                for fname in self._scheduled_date_fields().values():
                    if not post[fname]:
                        post[fname] = post.scheduled_date
        return super().action_split_per_media()

    def _check_post_access(self):
        self.check_access("write")
        for post in self:
            if not post.account_ids:
                raise UserError(
                    _("Please select at least one social account before publishing or scheduling.")
                )
            post._check_message_lengths()

    def _check_message_lengths(self):
        self.ensure_one()
        seen_media = set()
        for account in self.account_ids:
            media = account.media_id
            if not media or media.id in seen_media or media.max_post_length <= 0:
                continue
            seen_media.add(media.id)
            content = self._get_effective_message(media.media_type) or ""
            if len(content) > media.max_post_length:
                raise ValidationError(
                    _(
                        "The message for %(media)s is %(actual)d characters long, which exceeds "
                        "the maximum of %(limit)d characters. Please shorten your text.",
                        media=media.name,
                        actual=len(content),
                        limit=media.max_post_length,
                    )
                )

    def _prepare_live_post_values(self) -> list:
        self.ensure_one()
        per_account_dates = self._get_scheduled_date_per_accounts()
        now = fields.Datetime.now()
        vals_list = []
        existing_account_ids = set(self.live_post_ids.mapped("account_id").ids)
        for account in self.account_ids:
            if account.id in existing_account_ids:
                continue
            sched_dt = per_account_dates.get(account)
            is_future = bool(sched_dt and sched_dt > now)
            vals_list.append(
                {
                    "post_id": self.id,
                    "account_id": account.id,
                    "state": "posting" if is_future else "ready",
                }
            )
        return vals_list

    def _action_post(self):
        now = fields.Datetime.now()
        LivePost = self.env["social.live.post"]
        for post in self:
            vals_list = post._prepare_live_post_values()
            if vals_list:
                LivePost.create(vals_list)
            # Mark any previously scheduled live posts that are now due as ready
            due_live_posts = post.live_post_ids.filtered(
                lambda lp: (
                    lp.state == "posting" and (not lp.scheduled_date or lp.scheduled_date <= now)
                )
            )
            if due_live_posts:
                due_live_posts.write({"state": "ready"})
            ready_live_posts = post.live_post_ids.filtered(lambda lp: lp.state == "ready")
            if ready_live_posts:
                # Precompute shortened messages before dispatching
                ready_live_posts._compute_message()
                ready_live_posts._post()
            post._check_post_completion()

    def action_post_now(self):
        self._check_post_access()
        now = fields.Datetime.now()
        clear_sched = {"scheduled_date": False}
        for fname in self._scheduled_date_fields().values():
            clear_sched[fname] = False
        for post in self:
            post.write(
                {
                    **clear_sched,
                    "state": "posting",
                    "published_date": post.published_date or now,
                }
            )
            # Any already-created future-scheduled live posts become ready immediately
            scheduled_lps = post.live_post_ids.filtered(lambda lp: lp.state == "posting")
            if scheduled_lps:
                scheduled_lps.write({"state": "ready"})
            post._action_post()
        return True

    def action_add_to_queue(self) -> bool:
        self._check_post_access()
        now = fields.Datetime.now()
        cron = self.env.ref("social.ir_cron_post_scheduled", raise_if_not_found=False)
        for post in self:
            per_account = post._get_scheduled_date_per_accounts()
            scheduled_dates = [dt for dt in per_account.values() if dt]
            if not scheduled_dates:
                return post.action_post_now()
            past_dates = [dt for dt in scheduled_dates if dt < now]
            if past_dates:
                raise UserError(
                    _("You cannot schedule a post in the past. Please pick a future date and time.")
                )
            has_immediate = any(dt is False for dt in per_account.values())
            if has_immediate:
                post.write({"state": "posting", "published_date": now})
                post._action_post()
            else:
                post.write({"state": "scheduled"})
            if cron:
                for trigger_dt in sorted(set(scheduled_dates)):
                    cron._trigger(at=trigger_dt)
        return True

    def action_set_draft(self):
        self.check_access("write")
        self.write({"state": "draft"})
        return True

    def action_duplicate(self):
        self.ensure_one()
        copy_post = self.copy()
        return {
            "type": "ir.actions.act_window",
            "name": _("Social Post"),
            "res_model": "social.post",
            "res_id": copy_post.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }

    def action_reload(self):
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_redirect_to_clicks(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Link Statistics"),
            "res_model": "link.tracker",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("utm_reference", "=", f"social.post,{self.id}")],
            "target": "current",
        }

    def social_stream_post_action_my(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Feed Posts"),
            "res_model": "social.stream.post",
            "view_mode": "kanban,form",
            "views": [[False, "kanban"], [False, "form"]],
            "domain": self._get_stream_post_domain(),
            "target": "current",
        }

    def _check_post_completion(self) -> None:
        terminal_states = {"posted", "failed", "cancel"}
        for post in self:
            if post.state != "posting":
                continue
            live_posts = post.live_post_ids
            if not live_posts:
                continue
            live_account_ids = set(live_posts.mapped("account_id").ids)
            if not set(post.account_ids.ids).issubset(live_account_ids):
                continue
            if all(lp.state in terminal_states for lp in live_posts):
                problem_lps = live_posts.filtered(lambda lp: lp.state in ("failed", "cancel"))
                post.write(
                    {
                        "state": "posted",
                        "published_date": post.published_date or fields.Datetime.now(),
                    }
                )
                if problem_lps:
                    status_labels = dict(live_posts._fields["state"].selection)
                    summary_lines = [
                        f"{lp.account_id.display_name}: {status_labels.get(lp.state, lp.state)}"
                        for lp in problem_lps
                    ]
                    post.message_post(
                        body=_(
                            "Message partially posted. Issues detected: %(details)s",
                            details="; ".join(summary_lines),
                        )
                    )
                else:
                    post.message_post(body=_("Message posted"))

    @api.model
    def _cron_publish_scheduled(self) -> bool:
        now = fields.Datetime.now()
        due_posts = self.search(
            [
                ("state", "in", ("scheduled", "posting")),
                ("min_calendar_date", "<=", now),
            ]
        )
        for post in due_posts:
            if post.state == "scheduled":
                post.write({"state": "posting", "published_date": post.published_date or now})
            post._action_post()
        return True
