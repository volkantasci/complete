# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import Command, _, api, fields, models


class CompleteLivechatChannelSocial(models.Model):
    _inherit = "im_livechat.channel"

    social_account_ids = fields.One2many(
        comodel_name="social.account",
        inverse_name="livechat_channel_id",
        string="Social Accounts",
        domain=[("has_livechat", "=", True)],
    )
    social_discuss_channel_need_action_ids = fields.Many2many(
        comodel_name="discuss.channel",
        string="Awaiting Social Conversations",
        compute="_calc_social_need_action",
    )
    social_discuss_channel_need_action_count = fields.Integer(
        string="Awaiting Social Conversations Count",
        compute="_calc_social_need_action",
    )
    social_away_message = fields.Text(
        "Away Message",
        help="Automatic reply sent on social direct messages when no operator is available.",
    )
    has_active_accounts = fields.Boolean(
        string="Has Active Social Accounts",
        compute="_calc_has_active_accounts",
    )

    @api.depends("social_account_ids", "social_account_ids.livechat_awaiting_discuss_channel_ids")
    def _calc_social_need_action(self) -> None:
        DiscussChannel = self.env["discuss.channel"].sudo()
        for channel in self:
            domain = [
                ("livechat_channel_id", "=", channel.id),
                ("livechat_end_dt", "=", False),
                ("livechat_failure", "=", "no_agent"),
                ("livechat_social_account_id", "!=", False),
            ]
            awaiting = DiscussChannel.search(domain)
            channel.social_discuss_channel_need_action_ids = awaiting
            channel.social_discuss_channel_need_action_count = len(awaiting)

    def _calc_has_active_accounts(self) -> None:
        has_any = bool(self.env["social.account"].search_count([("has_livechat", "=", True)]))
        for channel in self:
            channel.has_active_accounts = has_any

    def action_view_social_need_action(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Awaiting Social Conversations"),
            "res_model": "discuss.channel",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("id", "in", self.social_discuss_channel_need_action_ids.ids)],
            "target": "current",
        }

    def _get_channel_name(
        self,
        /,
        *,
        visitor_user=None,
        guest=None,
        agent=None,
        chatbot_script=None,
        operator_model="",
        **kwargs,
    ):
        social_account = kwargs.get("social_account")
        if social_account:
            visitor_label = (
                visitor_user.display_name
                if visitor_user
                else (guest.name if guest else kwargs.get("guest_name") or _("Visitor"))
            )
            return f"{visitor_label} ({social_account.name})"
        return super()._get_channel_name(
            visitor_user=visitor_user,
            guest=guest,
            agent=agent,
            chatbot_script=chatbot_script,
            operator_model=operator_model,
            **kwargs,
        )

    def _social_get_session_args(self, social_account, guest_name=None, **kwargs):
        self.ensure_one()
        return {
            "social_account": social_account,
            "guest_name": guest_name or _("Visitor"),
        }

    def _social_livechat_on_media_message(
        self,
        social_account,
        message_id,
        guest_name,
        body,
        external_guest_id=None,
        attachments=None,
    ):
        """Route an inbound social account direct message into Discuss Live Chat."""
        self.ensure_one()
        if message_id and not social_account._social_try_lock_message_id(message_id):
            return self.env["discuss.channel"]

        # Deduplicate already-processed inbound message IDs via stored message marker
        if message_id:
            existing_msg = (
                self.env["mail.message"]
                .sudo()
                .search(
                    [
                        ("model", "=", "discuss.channel"),
                        ("message_id", "=", f"<social-{social_account.id}-{message_id}@social>"),
                    ],
                    limit=1,
                )
            )
            if existing_msg:
                return self.env["discuss.channel"].sudo().browse(existing_msg.res_id)

        guest_label = (guest_name or _("Social Visitor")).strip()
        MailGuest = self.env["mail.guest"].sudo()
        guest = MailGuest.search([("name", "=", guest_label)], limit=1)
        if not guest:
            guest = MailGuest.create({"name": guest_label})

        DiscussChannel = self.env["discuss.channel"].sudo()
        channel_name = self._get_channel_name(
            guest=guest,
            social_account=social_account,
        )
        discuss_channel = DiscussChannel.search(
            [
                ("channel_type", "=", "livechat"),
                ("livechat_channel_id", "=", self.id),
                ("livechat_social_account_id", "=", social_account.id),
                ("name", "=", channel_name),
            ],
            order="id desc",
            limit=1,
        )

        available_ops = self.available_operator_ids
        if discuss_channel:
            if discuss_channel.livechat_end_dt:
                reopen_vals = {"livechat_end_dt": False}
                if available_ops:
                    reopen_vals["livechat_failure"] = "no_answer"
                else:
                    reopen_vals["livechat_failure"] = "no_agent"
                discuss_channel.write(reopen_vals)
        else:
            now = fields.Datetime.now()
            members = [
                Command.create(
                    {
                        "guest_id": guest.id,
                        "livechat_member_type": "visitor",
                    }
                )
            ]
            if available_ops:
                operator = available_ops[:1]
                members.append(
                    Command.create(
                        {
                            "partner_id": operator.partner_id.id,
                            "livechat_member_type": "agent",
                            "last_interest_dt": now - timedelta(seconds=1),
                            "unpin_dt": now,
                        }
                    )
                )
                failure_state = "no_answer"
            else:
                failure_state = "no_agent"

            discuss_channel = DiscussChannel.create(
                {
                    "name": channel_name,
                    "channel_type": "livechat",
                    "livechat_channel_id": self.id,
                    "livechat_social_account_id": social_account.id,
                    "livechat_failure": failure_state,
                    "livechat_status": "in_progress",
                    "channel_member_ids": members,
                }
            )

        post_kwargs = {
            "body": body or "",
            "author_guest_id": guest.id,
            "author_id": False,
            "message_type": "comment",
            "subtype_xmlid": "mail.mt_comment",
        }
        if message_id:
            post_kwargs["message_id"] = f"<social-{social_account.id}-{message_id}@social>"
        if attachments:
            post_kwargs["attachments"] = attachments
        discuss_channel.with_context(social_inbound_message=True).message_post(**post_kwargs)

        if discuss_channel.livechat_failure == "no_agent" and self.social_away_message:
            discuss_channel.with_context(social_inbound_message=True).message_post(
                body=self.social_away_message,
                author_id=self.env.ref("base.partner_root").id,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
            # Automated away message must not clear unassigned no_agent status
            discuss_channel.write({"livechat_failure": "no_agent"})
        return discuss_channel


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    livechat_social_account_id = fields.Many2one(
        "social.account",
        string="Social Account",
        ondelete="set null",
        index="btree_not_null",
    )

    def message_post(self, **kwargs):
        message = super().message_post(**kwargs)
        if (
            self.livechat_social_account_id
            and not self.env.context.get("social_inbound_message")
            and message.message_type == "comment"
            and message.author_id
        ):
            if self.livechat_social_account_id._social_try_lock_message_id(f"out:{message.id}"):
                self._send_social_message(message)
        return message

    def _send_social_message(self, message):
        """Extension hook for connector modules to dispatch operator replies back to the network."""
        self.ensure_one()
        return True

    def _send_social_reaction(self, message, content, action):
        """Extension hook for connector modules to mirror operator emoji reactions."""
        self.ensure_one()
        return True

    def _fetch_social_messages(self):
        """Extension hook for connector modules to pull inbound direct messages."""
        return True

    def _store_channel_fields(self, res) -> None:
        super()._store_channel_fields(res)

        def is_social_livechat(channel):
            return bool(channel.channel_type == "livechat" and channel.livechat_social_account_id)

        res.attr(
            "livechat_social_account_id",
            lambda c: c.livechat_social_account_id.id or False,
            predicate=is_social_livechat,
        )
        res.attr(
            "livechat_failure",
            lambda c: c.livechat_failure or False,
            predicate=is_social_livechat,
        )
        res.attr(
            "social_account_name",
            lambda c: c.livechat_social_account_id.name or "",
            predicate=is_social_livechat,
        )
        res.attr(
            "social_account_image_url",
            lambda c: (
                f"/web/image/social.account/{c.livechat_social_account_id.id}/image"
                if c.livechat_social_account_id.image
                else f"/web/image/social.media/{c.livechat_social_account_id.media_id.id}/image"
            ),
            predicate=is_social_livechat,
        )
        res.attr(
            "social_account_media_image_url",
            lambda c: f"/web/image/social.media/{c.livechat_social_account_id.media_id.id}/image",
            predicate=is_social_livechat,
        )


class CompleteMailMessageSocial(models.Model):
    _inherit = "mail.message"

    def _message_reaction(self, content, action, partner, guest, store=None) -> None:
        res = super()._message_reaction(content, action, partner, guest, store=store)
        if self.model == "discuss.channel" and self.res_id and partner:
            channel = self.env["discuss.channel"].sudo().browse(self.res_id).exists()
            if channel and channel.livechat_social_account_id:
                channel._send_social_reaction(self, content, action)
        return res
