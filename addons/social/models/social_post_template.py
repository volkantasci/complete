# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import re

from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

URL_EXTRACT_RE = re.compile(r"(https?://[^\s<>\"']+)", re.IGNORECASE)


class CompleteSocialPostTemplate(models.Model):
    _name = "social.post.template"
    _description = "Social Post Template"
    _rec_name = "display_message"
    _rec_names_search = ("display_message",)

    def _default_is_split_per_media(self):
        accounts = self.env["social.account"].search(self._get_default_accounts_domain())
        return len(set(accounts.mapped("media_id").ids)) <= 1 and bool(accounts)

    message = fields.Text(string="Message")
    image_ids = fields.Many2many(
        "social.post.image",
        "social_post_template_image_rel",
        "template_id",
        "image_id",
        string="Attach Images",
        bypass_search_access=True,
    )
    first_comment = fields.Text("Scheduled first comment")
    display_message = fields.Char(
        string="Display Message",
        compute="_calc_display_message",
        search="_search_display_message",
    )
    image_urls = fields.Text(
        string="Image URLs",
        compute="_calc_image_urls",
    )
    is_split_per_media = fields.Boolean(
        string="Split Per Network",
        default=_default_is_split_per_media,
    )
    social_post_mentions = fields.Text("Mentions by Media", default="{}")
    max_post_length_per_media = fields.Json(
        string="Max Post Length Per Media",
        compute="_calc_max_post_length_per_media",
    )
    account_ids = fields.Many2many(
        comodel_name="social.account",
        string="Social Accounts",
        compute="_calc_account_ids",
        store=True,
        readonly=False,
    )
    has_active_accounts = fields.Boolean(
        string="Has Active Accounts",
        compute="_calc_has_active_accounts",
    )

    # Built-in clean-room sandbox per-network fields for split-per-network mode & live previews
    sandbox_community_message = fields.Text("Community Page Message")
    sandbox_community_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_tmpl_community_img_rel",
        "template_id",
        "image_id",
        string="Community Page Images",
        bypass_search_access=True,
    )
    sandbox_community_first_comment = fields.Text("Community Page First Comment")
    display_sandbox_community_preview = fields.Boolean(
        compute="_compute_display_media_previews",
    )
    sandbox_community_preview = fields.Html(
        "Community Page Preview",
        compute="_compute_sandbox_previews",
        sanitize=False,
    )

    sandbox_microblog_message = fields.Text("Microblog Message")
    sandbox_microblog_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_tmpl_microblog_img_rel",
        "template_id",
        "image_id",
        string="Microblog Images",
        bypass_search_access=True,
    )
    sandbox_microblog_first_comment = fields.Text("Microblog First Comment")
    display_sandbox_microblog_preview = fields.Boolean(
        compute="_compute_display_media_previews",
    )
    sandbox_microblog_preview = fields.Html(
        "Microblog Preview",
        compute="_compute_sandbox_previews",
        sanitize=False,
    )

    sandbox_network_message = fields.Text("Pro Network Message")
    sandbox_network_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_tmpl_network_img_rel",
        "template_id",
        "image_id",
        string="Pro Network Images",
        bypass_search_access=True,
    )
    sandbox_network_first_comment = fields.Text("Pro Network First Comment")
    display_sandbox_network_preview = fields.Boolean(
        compute="_compute_display_media_previews",
    )
    sandbox_network_preview = fields.Html(
        "Pro Network Preview",
        compute="_compute_sandbox_previews",
        sanitize=False,
    )

    sandbox_gallery_message = fields.Text("Photo Gallery Message")
    sandbox_gallery_image_ids = fields.Many2many(
        "social.post.image",
        "social_post_tmpl_gallery_img_rel",
        "template_id",
        "image_id",
        string="Photo Gallery Images",
        bypass_search_access=True,
    )
    sandbox_gallery_first_comment = fields.Text("Photo Gallery First Comment")
    display_sandbox_gallery_preview = fields.Boolean(
        compute="_compute_display_media_previews",
    )
    sandbox_gallery_preview = fields.Html(
        "Photo Gallery Preview",
        compute="_compute_sandbox_previews",
        sanitize=False,
    )

    display_empty_preview = fields.Boolean(
        "Show Empty Preview Placeholder",
        compute="_compute_display_media_previews",
    )

    @api.model
    def _message_fields(self):
        return {
            "sandbox_community": "sandbox_community_message",
            "sandbox_microblog": "sandbox_microblog_message",
            "sandbox_network": "sandbox_network_message",
            "sandbox_gallery": "sandbox_gallery_message",
        }

    @api.model
    def _images_fields(self):
        return {
            "sandbox_community": "sandbox_community_image_ids",
            "sandbox_microblog": "sandbox_microblog_image_ids",
            "sandbox_network": "sandbox_network_image_ids",
            "sandbox_gallery": "sandbox_gallery_image_ids",
        }

    @api.model
    def _first_comment_fields(self) -> dict:
        return {
            "sandbox_community": "sandbox_community_first_comment",
            "sandbox_microblog": "sandbox_microblog_first_comment",
            "sandbox_network": "sandbox_network_first_comment",
            "sandbox_gallery": "sandbox_gallery_first_comment",
        }

    @api.model
    def _get_post_message_modifying_fields(self) -> list:
        return [
            "message",
            "image_ids",
            "first_comment",
            "is_split_per_media",
            "account_ids",
            *self._message_fields().values(),
            *self._images_fields().values(),
            *self._first_comment_fields().values(),
        ]

    def _get_default_accounts_domain(self) -> list:
        current_cid = self.env.company.id
        return ["|", ("company_id", "=", False), ("company_id", "=", current_cid)]

    def _calc_account_ids(self) -> None:
        allowed = self.env["social.account"].search(self._get_default_accounts_domain())
        for record in self:
            if not record.account_ids and 0 < len(allowed) <= 3:
                record.account_ids = allowed

    @api.depends("account_ids")
    def _calc_has_active_accounts(self) -> None:
        has_any = bool(self.env["social.account"].search_count(self._get_default_accounts_domain()))
        for record in self:
            record.has_active_accounts = has_any

    @api.depends(
        "message",
        "is_split_per_media",
        "account_ids.media_id.name",
        "sandbox_community_message",
        "sandbox_microblog_message",
        "sandbox_network_message",
        "sandbox_gallery_message",
    )
    def _calc_display_message(self) -> None:
        msg_fields = self._message_fields()
        for record in self:
            text = ""
            if not record.is_split_per_media and record.message:
                text = record.message
            else:
                for fname in msg_fields.values():
                    val = record[fname]
                    if val:
                        text = val
                        break
                if not text and record.message:
                    text = record.message
            if not text:
                media_names = list(dict.fromkeys(record.account_ids.mapped("media_id.name")))
                text = ", ".join(media_names)
            record.display_message = text

    @api.model
    def _search_display_message(self, operator, value):
        domain = [("message", operator, value)]
        for fname in self._message_fields().values():
            domain = ["|", (fname, operator, value)] + domain
        return domain

    @api.model
    def _resolve_image_url(self, img):
        real_id = img._origin.id if not isinstance(img.id, int) else img.id
        if isinstance(real_id, int):
            return f"/web/image/social.post.image/{real_id}/raw"
        att = img.attachment_id
        att_id = att._origin.id if not isinstance(att.id, int) else att.id
        if isinstance(att_id, int):
            return f"/web/image/ir.attachment/{att_id}/raw"
        return ""

    @api.depends(
        "image_ids",
        "image_ids.attachment_id.checksum",
        "sandbox_community_image_ids",
        "sandbox_microblog_image_ids",
        "sandbox_network_image_ids",
        "sandbox_gallery_image_ids",
    )
    def _calc_image_urls(self) -> None:
        img_fields = self._images_fields()
        for record in self:
            seen_checksums = set()
            urls = []
            all_images = record.image_ids
            for fname in img_fields.values():
                all_images |= record[fname]
            for img in all_images:
                checksum = img.attachment_id.checksum or f"id-{img.id}"
                if checksum in seen_checksums:
                    continue
                seen_checksums.add(checksum)
                url = self._resolve_image_url(img)
                if url:
                    urls.append(url)
            record.image_urls = json.dumps(urls)

    @api.depends("account_ids.media_id.max_post_length", "account_ids.media_id.media_type")
    def _calc_max_post_length_per_media(self) -> None:
        for record in self:
            seen_media_ids = set()
            limits = []
            for account in record.account_ids:
                media = account.media_id
                if media and media.id not in seen_media_ids and media.max_post_length > 0:
                    seen_media_ids.add(media.id)
                    limits.append(
                        {
                            "mediaId": media.id,
                            "mediaType": media.media_type or "",
                            "mediaName": media.name,
                            "maxPostLength": media.max_post_length,
                        }
                    )
            record.max_post_length_per_media = limits

    @api.depends(
        "account_ids.media_id.media_type",
        "message",
        "image_ids",
        "is_split_per_media",
        "sandbox_community_message",
        "sandbox_community_image_ids",
        "sandbox_microblog_message",
        "sandbox_microblog_image_ids",
        "sandbox_network_message",
        "sandbox_network_image_ids",
        "sandbox_gallery_message",
        "sandbox_gallery_image_ids",
    )
    def _compute_display_media_previews(self):
        for record in self:
            selected_types = set(record.account_ids.mapped("media_id.media_type"))
            has_unified_content = bool((record.message or "").strip() or record.image_ids)
            any_preview = False
            for mtype in (
                "sandbox_community",
                "sandbox_microblog",
                "sandbox_network",
                "sandbox_gallery",
            ):
                if record.is_split_per_media:
                    has_media_content = bool(
                        (record[f"{mtype}_message"] or "").strip() or record[f"{mtype}_image_ids"]
                    )
                else:
                    has_media_content = has_unified_content
                show = mtype in selected_types and (has_media_content or record.is_split_per_media)
                record[f"display_{mtype}_preview"] = show
                if show:
                    any_preview = True
            record.display_empty_preview = not any_preview

    def _get_effective_message(self, media_type):
        self.ensure_one()
        if self.is_split_per_media:
            fname = self._message_fields().get(media_type)
            if fname:
                return self[fname] or ""
        return self.message or ""

    def _get_effective_images(self, media_type):
        self.ensure_one()
        if self.is_split_per_media:
            fname = self._images_fields().get(media_type)
            if fname:
                return self[fname]
        return self.image_ids

    def _get_effective_first_comment(self, media_type):
        self.ensure_one()
        if self.is_split_per_media:
            fname = self._first_comment_fields().get(media_type)
            if fname:
                return self[fname] or ""
        return self.first_comment or ""

    @api.depends(
        "account_ids.name",
        "account_ids.social_account_handle",
        "account_ids.media_id",
        "message",
        "image_ids",
        "first_comment",
        "is_split_per_media",
        "sandbox_community_message",
        "sandbox_community_image_ids",
        "sandbox_community_first_comment",
        "sandbox_microblog_message",
        "sandbox_microblog_image_ids",
        "sandbox_microblog_first_comment",
        "sandbox_network_message",
        "sandbox_network_image_ids",
        "sandbox_network_first_comment",
        "sandbox_gallery_message",
        "sandbox_gallery_image_ids",
        "sandbox_gallery_first_comment",
    )
    def _compute_sandbox_previews(self):
        for record in self:
            for mtype in (
                "sandbox_community",
                "sandbox_microblog",
                "sandbox_network",
                "sandbox_gallery",
            ):
                accounts = record.account_ids.filtered(lambda a, mt=mtype: a.media_type == mt)
                if not accounts:
                    record[f"{mtype}_preview"] = False
                    continue
                vals = record._prepare_preview_values(mtype)
                record[f"{mtype}_preview"] = record._render_preview_html(vals)

    def _prepare_preview_values(self, media) -> dict:
        self.ensure_one()
        accounts = self.account_ids.filtered(lambda a: a.media_type == media)
        primary_account = accounts[:1]
        media_rec = primary_account.media_id
        msg = self._get_effective_message(media)
        images = self._get_effective_images(media)
        first_comment = self._get_effective_first_comment(media)
        image_urls = [url for img in images if (url := self._resolve_image_url(img))]
        return {
            "media_type": media,
            "media_id": media_rec.id if media_rec else 0,
            "media_name": media_rec.name if media_rec else "",
            "account_name": primary_account.name if primary_account else _("Social Account"),
            "account_handle": (primary_account.social_account_handle if primary_account else "")
            or "",
            "message": msg,
            "image_urls": image_urls,
            "first_comment": first_comment,
            "extracted_url": self._extract_url_from_message(msg),
        }

    def _render_preview_html(self, vals):
        media_id = vals.get("media_id")
        icon_src = f"/web/image/social.media/{media_id}/image" if media_id else ""
        account_name = escape(vals.get("account_name") or "")
        handle = escape(vals.get("account_handle") or vals.get("media_name") or "")
        msg = escape(vals.get("message") or "").replace("\n", Markup("<br/>"))
        image_urls = vals.get("image_urls") or []
        first_comment = (vals.get("first_comment") or "").strip()

        images_html = Markup("")
        if len(image_urls) == 1:
            images_html = Markup(
                '<div class="o_social_preview_media mt-2">'
                '<img src="%s" alt="Preview" class="w-100 rounded object-fit-cover" '
                'style="max-height: 240px;"/>'
                "</div>"
            ) % escape(image_urls[0])
        elif len(image_urls) >= 2:
            overflow = len(image_urls) - 2
            overlay = (
                Markup('<span class="o_social_preview_more_badge">+%d</span>') % overflow
                if overflow > 0
                else Markup("")
            )
            images_html = Markup(
                '<div class="o_social_preview_media_grid d-flex gap-1 mt-2">'
                '<div class="flex-fill position-relative">'
                '<img src="%s" alt="Preview 1" class="w-100 rounded object-fit-cover" '
                'style="height: 168px;"/></div>'
                '<div class="flex-fill position-relative">'
                '<img src="%s" alt="Preview 2" class="w-100 rounded object-fit-cover" '
                'style="height: 168px;"/>%s</div>'
                "</div>"
            ) % (escape(image_urls[0]), escape(image_urls[1]), overlay)

        footer_comment = (
            Markup(
                '<div class="o_social_preview_footer border-top mt-2 pt-2 d-flex '
                'justify-content-between align-items-center text-muted small">'
                '<span class="text-nowrap flex-shrink-0">1 Comment</span>'
                '<span class="text-truncate ms-2">%s</span>'
                "</div>"
            )
            % escape(first_comment[:72])
            if first_comment
            else Markup("")
        )

        icon_tag = (
            Markup(
                '<img src="%s" alt="%s" class="o_social_preview_icon rounded flex-shrink-0" '
                'width="24" height="24"/>'
            )
            % (escape(icon_src), escape(vals.get("media_name") or ""))
            if icon_src
            else Markup("")
        )

        return Markup(
            '<div class="o_social_preview_card rounded border p-3 mb-3">'
            '<div class="d-flex align-items-center gap-2 mb-2">'
            "%s"
            '<div class="min-w-0">'
            '<div class="fw-bold text-truncate">%s</div>'
            '<div class="text-muted small text-truncate">%s &middot; Just now</div>'
            "</div>"
            "</div>"
            '<div class="o_social_preview_message text-break">%s</div>'
            "%s"
            "%s"
            "</div>"
        ) % (icon_tag, account_name, handle, msg, images_html, footer_comment)

    @api.constrains("message", "image_ids", "is_split_per_media")
    def _check_post_content(self):
        for record in self:
            if not record.is_split_per_media:
                has_text = bool((record.message or "").strip())
                has_images = bool(record.image_ids)
                if not has_text and not has_images:
                    raise ValidationError(
                        _("Please enter a post message or attach at least one image.")
                    )

    @api.model
    def action_copy_images(self, image_ids) -> list:
        """Duplicate social.post.image wrappers so per-network tabs isolate image edits."""
        if not image_ids:
            return []
        source_images = self.env["social.post.image"].browse(image_ids).exists()
        copied_ids = []
        for img in source_images:
            copy_rec = self.env["social.post.image"].create(
                {
                    "attachment_id": img.attachment_id.id,
                    "sequence": img.sequence,
                }
            )
            copied_ids.append(copy_rec.id)
        return copied_ids

    def _compute_message_by_media(self) -> None:
        for record in self:
            for fname in self._message_fields().values():
                if not record[fname] and record.message:
                    record[fname] = record.message

    def _compute_images_by_media(self) -> None:
        for record in self:
            if not record.image_ids:
                continue
            src_ids = record.image_ids.ids
            for fname in self._images_fields().values():
                if not record[fname]:
                    copied = self.action_copy_images(src_ids)
                    record[fname] = [(6, 0, copied)]

    def _compute_first_comment_by_media(self) -> None:
        for record in self:
            for fname in self._first_comment_fields().values():
                if not record[fname] and record.first_comment:
                    record[fname] = record.first_comment

    def action_split_per_media(self):
        """Copy shared fields into per-network tabs and activate split mode."""
        for record in self:
            record._compute_message_by_media()
            record._compute_images_by_media()
            record._compute_first_comment_by_media()
            record.is_split_per_media = True
        return True

    def _prepare_social_post_values(self) -> dict:
        self.ensure_one()
        vals = {
            "message": self.message,
            "first_comment": self.first_comment,
            "is_split_per_media": self.is_split_per_media,
            "social_post_mentions": self.social_post_mentions,
            "account_ids": [(6, 0, self.account_ids.ids)],
            "image_ids": [(6, 0, self.action_copy_images(self.image_ids.ids))],
        }
        for fname in self._message_fields().values():
            vals[fname] = self[fname]
        for fname in self._first_comment_fields().values():
            vals[fname] = self[fname]
        for fname in self._images_fields().values():
            vals[fname] = [(6, 0, self.action_copy_images(self[fname].ids))]
        return vals

    def action_generate_post(self) -> dict:
        self.ensure_one()
        post = self.env["social.post"].create(self._prepare_social_post_values())
        return {
            "type": "ir.actions.act_window",
            "name": _("Social Post"),
            "res_model": "social.post",
            "res_id": post.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }

    @api.model
    def _prepare_post_content(self, message, media_type, **kw) -> str:
        return (message or "").strip()

    @api.model
    def _extract_url_from_message(self, message) -> str | bool:
        if not message:
            return False
        match = URL_EXTRACT_RE.search(message)
        return match.group(1) if match else False
