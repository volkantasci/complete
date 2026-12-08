# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from .domain_guard import parse_domain_expr


class MailingMailing(models.Model):
    _inherit = "mailing.mailing"

    use_in_marketing_automation = fields.Boolean(
        string="Specific Mailing for Marketing Automation",
        default=False,
    )
    marketing_activity_ids = fields.One2many(
        comodel_name="marketing.activity",
        inverse_name="mass_mailing_id",
        string="Marketing Activities",
    )

    @api.model
    def default_get(self, fields_list: list[str]) -> dict:
        defaults = super().default_get(fields_list)
        if self.env.context.get("default_use_in_marketing_automation"):
            if "mailing_type" in fields_list and not defaults.get("mailing_type"):
                defaults["mailing_type"] = "mail"
            if (
                "subject" in fields_list
                and not defaults.get("subject")
                and self.env.context.get("default_name")
            ):
                defaults["subject"] = self.env.context["default_name"]
        return defaults

    def _resolve_activity_id_for_links(self) -> int | None:
        self.ensure_one()
        ctx_act = self.env.context.get("marketing_activity_id")
        if ctx_act:
            return int(ctx_act)
        if self.marketing_activity_ids:
            return self.marketing_activity_ids[0].id
        return None

    def _get_link_tracker_values(self) -> dict:
        vals = super()._get_link_tracker_values()
        if self.use_in_marketing_automation:
            act_id = self._resolve_activity_id_for_links()
            if act_id:
                vals["utm_reference"] = f"marketing.activity,{act_id}"
            if self.campaign_id:
                vals["campaign_id"] = self.campaign_id.id
        return vals

    def convert_links(self) -> dict:
        res = {}
        auto_mailings = self.filtered("use_in_marketing_automation")
        standard = self - auto_mailings
        if standard:
            res.update(super(MailingMailing, standard).convert_links())
        for mailing in auto_mailings:
            html = mailing.body_html or ""
            tracker_vals = mailing._get_link_tracker_values()
            res[mailing.id] = self.env["mail.render.mixin"]._shorten_links(
                html,
                tracker_vals,
                blacklist=["/unsubscribe_from_list", "/view"],
            )
        return res

    def _get_seen_list_extra(self, query) -> None:
        super()._get_seen_list_extra(query)
        mt_alias = query.table._make_alias(
            "marketing_trace_id", self.env["marketing.trace"].sudo()
        )
        query.add_join(
            "LEFT JOIN",
            mt_alias,
            None,
            SQL("%s = %s", query.table.marketing_trace_id, mt_alias.id),
        )
        query.add_where(SQL("COALESCE(%s, FALSE) = FALSE", mt_alias.is_test))

    @api.ondelete(at_uninstall=False)
    def _unlink_if_no_linked_activities(self) -> None:
        used = self.filtered("marketing_activity_ids")
        if used:
            names = ", ".join(used.mapped("marketing_activity_ids.name"))
            raise UserError(
                self.env._(
                    "Cannot delete a mailing that is still attached to marketing automation "
                    "step(s): %(steps)s.",
                    steps=names,
                )
            )

    def action_retry_failed(self, extra_domain=None):
        if any(self.mapped("use_in_marketing_automation")):
            raise UserError(
                self.env._(
                    "Failed deliveries for Marketing Automation mailings must be managed "
                    "from the campaign workflow rather than retried directly."
                )
            )
        return super().action_retry_failed(extra_domain=extra_domain)

    def action_save_and_go_back(self) -> dict:
        params: dict = {}
        if self:
            rec = self[0]
            camp = rec.marketing_activity_ids[:1].campaign_id
            if not camp and rec.campaign_id:
                camp = (
                    self.env["marketing.campaign"]
                    .sudo()
                    .search([("utm_campaign_id", "=", rec.campaign_id.id)], limit=1)
                )
            if camp:
                params["campaign_id"] = camp.id
        return {
            "type": "ir.actions.client",
            "tag": "marketing_automation.save_and_back",
            "params": params,
        }


class MailingTrace(models.Model):
    _inherit = "mailing.trace"

    marketing_trace_id = fields.Many2one(
        comodel_name="marketing.trace",
        string="Marketing Trace",
        ondelete="cascade",
        index=True,
    )

    def set_opened(self, domain=None):
        traces = super().set_opened(domain=domain)
        mk_traces = traces.mapped("marketing_trace_id")
        if mk_traces:
            mk_traces.sudo().process_event("mail_open")
        return traces

    def set_clicked(self, domain=None):
        traces = super().set_clicked(domain=domain)
        mk_traces = traces.mapped("marketing_trace_id")
        if mk_traces:
            mk_traces.sudo().process_event("mail_click")
        return traces

    def set_replied(self, domain=None):
        traces = super().set_replied(domain=domain)
        mk_traces = traces.mapped("marketing_trace_id")
        if mk_traces:
            mk_traces.sudo().process_event("mail_reply")
        return traces

    def set_bounced(self, domain=None, failure_reason=False, failure_type=False):
        traces = super().set_bounced(
            domain=domain, failure_reason=failure_reason, failure_type=failure_type
        )
        mk_traces = traces.mapped("marketing_trace_id")
        if mk_traces:
            mk_traces.sudo().process_event("mail_bounce")
        return traces

    def set_failed(self, domain=None, failure_reason=False, failure_type=False):
        traces = super().set_failed(
            domain=domain, failure_reason=failure_reason, failure_type=failure_type
        )
        for mt in traces.filtered("marketing_trace_id"):
            msg = failure_reason or failure_type or self.env._("Email sending failed.")
            mt.marketing_trace_id.sudo().action_set_error(
                message=str(msg), check_participant_completed=True
            )
        return traces


class MailComposeMessage(models.TransientModel):
    _inherit = "mail.compose.message"

    marketing_activity_id = fields.Many2one(
        comodel_name="marketing.activity",
        string="Marketing Activity",
    )

    def _prepare_mail_values_mailing_traces(self, mail_values_all: dict) -> dict:
        trace_vals_all = super()._prepare_mail_values_mailing_traces(mail_values_all)
        trace_map: dict[int, int] = dict(self.env.context.get("marketing_trace_map") or {})
        act_id = self.marketing_activity_id.id or self.env.context.get("marketing_activity_id")
        if act_id and not trace_map:
            matched = self.env["marketing.trace"].sudo().search([
                ("activity_id", "=", act_id),
                ("res_id", "in", list(mail_values_all.keys())),
                ("state", "=", "scheduled"),
            ])
            for mk_trace in matched:
                trace_map.setdefault(mk_trace.res_id, mk_trace.id)
        for res_id, vals in trace_vals_all.items():
            if vals and res_id in trace_map:
                vals["marketing_trace_id"] = trace_map[res_id]
        return trace_vals_all


class MailingList(models.Model):
    _inherit = "mailing.list"

    def _post_subscribe_hook(self, contacts_in, contacts_out) -> None:
        super()._post_subscribe_hook(contacts_in, contacts_out)
        if not self:
            return
        campaigns = self.env["marketing.campaign"].sudo().search([
            ("active", "=", True),
            ("state", "=", "running"),
            ("enroll_type", "=", "action"),
            ("enroll_action_type", "=", "subscribe"),
            ("model_name", "=", "res.partner"),
            ("mailing_list_ids", "in", self.ids),
        ])
        if not campaigns:
            return

        empty_partner = self.env["res.partner"]
        partners_in = contacts_in.mapped("partner_id") if contacts_in else empty_partner
        partners_out = contacts_out.mapped("partner_id") if contacts_out else empty_partner

        for campaign in campaigns:
            if partners_in:
                extra_dom = parse_domain_expr(self.env, campaign.enroll_domain)
                eligible_in = self.env["res.partner"].sudo().search(
                    [("id", "in", partners_in.ids), *extra_dom]
                )
                if eligible_in:
                    campaign._enroll_record_ids(eligible_in.ids)

            if partners_out:
                still_subscribed = set(
                    self.env["mailing.subscription"].sudo().search([
                        ("list_id", "in", campaign.mailing_list_ids.ids),
                        ("opt_out", "=", False),
                        ("contact_id.partner_id", "in", partners_out.ids),
                    ]).mapped("contact_id.partner_id").ids
                )
                dropped_ids = [pid for pid in partners_out.ids if pid not in still_subscribed]
                if dropped_ids:
                    active_parts = self.env["marketing.participant"].sudo().search([
                        ("campaign_id", "=", campaign.id),
                        ("is_test", "=", False),
                        ("state", "=", "running"),
                        ("res_id", "in", dropped_ids),
                    ])
                    if active_parts:
                        active_parts.action_set_rejected(
                            trace_message=self.env._(
                                "Contact unsubscribed from the linked mailing list."
                            )
                        )


class MailingFilter(models.Model):
    _inherit = "mailing.filter"

    mailing_model_id = fields.Many2one(
        domain=[
            "|",
            ("is_mailing_enabled", "=", True),
            "&",
            ("is_mail_thread", "=", True),
            ("model", "!=", "mail.blacklist"),
        ],
    )


class MailingTraceReport(models.Model):
    _inherit = "mailing.trace.report"

    def _report_get_request_where_items(self):
        items = list(super()._report_get_request_where_items())
        items.append(SQL("COALESCE(mailing.use_in_marketing_automation, FALSE) = FALSE"))
        return items


class IrActionsServer(models.Model):
    _inherit = "ir.actions.server"

    marketing_activity_ids = fields.One2many(
        comodel_name="marketing.activity",
        inverse_name="server_action_id",
        string="Marketing Activities",
    )

    def action_delete_linked_step(self) -> dict:
        """Remove the linked marketing.activity when clicking Remove inside a step modal."""
        act_id = self.env.context.get("mkauto_activity_id")
        if act_id:
            act = self.env["marketing.activity"].browse(act_id).exists()
            if act:
                act.action_delete_step("activity")
        return {"type": "ir.actions.act_window_close"}


class UtmCampaign(models.Model):
    _inherit = "utm.campaign"

    user_id = fields.Many2one(index=True)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_linked_marketing_campaigns(self) -> None:
        linked = (
            self.env["marketing.campaign"]
            .sudo()
            .with_context(active_test=False)
            .search([("utm_campaign_id", "in", self.ids)])
        )
        if linked:
            titles = ", ".join(linked.mapped("name"))
            raise UserError(
                self.env._(
                    "Cannot delete UTM campaign(s) linked to Marketing Automation "
                    "campaign(s): %(names)s.",
                    names=titles,
                )
            )
