# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import re
import unicodedata
from datetime import timedelta

from lxml import html as lxml_html
from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, html2plaintext

from .knowledge_article_member import PERMISSION_VALUES

CATEGORY_VALUES = [
    ("workspace", "Workspace"),
    ("private", "Private"),
    ("shared", "Shared"),
]

DEFAULT_TRASH_LIMIT_DAYS = 30
DEFAULT_FTS_CUTOFF = 100

PORTAL_BASE_WRITE_FIELDS = frozenset(
    {
        "name",
        "body",
        "icon",
        "full_width",
        "is_locked",
        "is_article_item",
        "stage_id",
        "sequence",
        "article_properties",
        "article_properties_definition",
    }
)
PORTAL_PRIVATE_EXTRA_FIELDS = frozenset({"active", "to_delete", "parent_id"})


def _want_true(operator, value):
    """Interpret Odoo 20 boolean search domains supporting '=', '!=', 'in', 'not in'."""
    if operator in ("in", "not in"):
        vals = (
            set(value)
            if hasattr(value, "__iter__") and not isinstance(value, (str, bytes))
            else {value}
        )
        if operator == "in":
            return True in vals and False not in vals
        return False in vals and True not in vals
    if operator == "!=":
        return not bool(value)
    return bool(value)


def _is_emoji_char(ch):
    cp = ord(ch)
    if cp in (0x200D, 0xFE0E, 0xFE0F, 0x20E3):
        return True
    if (
        0x1F300 <= cp <= 0x1FAFF
        or 0x2600 <= cp <= 0x27BF
        or 0x2300 <= cp <= 0x23FF
        or 0x1F1E6 <= cp <= 0x1F1FF
    ):
        return True
    return unicodedata.category(ch) == "So"


def _split_leading_emoji(raw_text):
    """Split a leading emoji cluster from a title string, returning (emoji, rest)."""
    if not raw_text or not isinstance(raw_text, str):
        return False, raw_text
    stripped = raw_text.lstrip()
    if not stripped or not _is_emoji_char(stripped[0]):
        return False, raw_text
    idx = 0
    length = len(stripped)
    while idx < length:
        ch = stripped[idx]
        if _is_emoji_char(ch):
            idx += 1
            if idx < length and stripped[idx] == "\u200d":
                idx += 1
                continue
        else:
            break
    emoji_part = stripped[:idx].strip()
    rest = stripped[idx:].lstrip()
    if not emoji_part:
        return False, raw_text
    return emoji_part, rest


def _rewrite_embedded_ids(body_html, id_map, parent_id=None):
    """Rewrite article links, embedded view parent/active IDs, and strip history attrs."""
    if not body_html:
        return body_html
    try:
        doc = lxml_html.fromstring(f"<div>{body_html}</div>")
    except Exception:
        return body_html

    for el in doc.xpath("//*[@data-last-history-commits]"):
        del el.attrib["data-last-history-commits"]

    for link in doc.xpath(
        "//a[contains(concat(' ', normalize-space(@class), ' '), ' o_knowledge_article_link ')]"
    ):
        raw_res_id = link.attrib.get("data-res_id")
        if raw_res_id and raw_res_id.isdigit():
            mapped = id_map.get(int(raw_res_id))
            if mapped:
                link.attrib["data-res_id"] = str(mapped)
                link.attrib["href"] = f"/knowledge/article/{mapped}"

    for embedded in doc.xpath("//*[@data-embedded-props]"):
        raw_props = embedded.attrib.get("data-embedded-props")
        if not raw_props:
            continue
        try:
            props = json.loads(raw_props)
        except Exception:
            continue
        changed = False
        if isinstance(props, dict):
            view_props = props.get("viewProps")
            if isinstance(view_props, dict):
                ctx = view_props.get("context")
                if isinstance(ctx, dict):
                    for key in ("active_id", "default_parent_id"):
                        old_val = ctx.get(key)
                        if isinstance(old_val, int) and old_val in id_map:
                            ctx[key] = id_map[old_val]
                            changed = True
                        elif (
                            parent_id
                            and old_val in (False, None, 0)
                            and key in ("active_id", "default_parent_id")
                        ):
                            ctx[key] = parent_id
                            changed = True
                if "active_id" in view_props and isinstance(view_props["active_id"], int):
                    if view_props["active_id"] in id_map:
                        view_props["active_id"] = id_map[view_props["active_id"]]
                        changed = True
                # Rewrite domain entries referencing old parent_id
                domain = view_props.get("domain")
                if isinstance(domain, list):
                    new_domain = []
                    for term in domain:
                        if (
                            isinstance(term, list)
                            and len(term) == 3
                            and term[0] == "parent_id"
                            and term[1] == "="
                            and isinstance(term[2], int)
                            and term[2] in id_map
                        ):
                            new_domain.append(["parent_id", "=", id_map[term[2]]])
                            changed = True
                        else:
                            new_domain.append(term)
                    view_props["domain"] = new_domain
            if (
                "articleId" in props
                and isinstance(props["articleId"], int)
                and props["articleId"] in id_map
            ):
                props["articleId"] = id_map[props["articleId"]]
                changed = True
        if changed:
            embedded.attrib["data-embedded-props"] = json.dumps(props)

    inner = "".join(lxml_html.tostring(child, encoding="unicode") for child in doc)
    if doc.text:
        inner = doc.text + inner
    return inner


class KnowledgeArticle(models.Model):
    _name = "knowledge.article"
    _description = "Knowledge Article"
    _inherit = ["mail.thread", "mail.activity.mixin", "html.field.history.mixin"]
    _parent_store = True
    _mail_post_access = "read"
    _order = "favorite_count desc, write_date desc, id desc"

    active = fields.Boolean(string="Active", default=True, index=True)
    name = fields.Char(string="Title", index="trigram", tracking=20)
    body = fields.Html(
        string="Body",
        prefetch=False,
        sanitize=True,
        sanitize_attributes=False,
        sanitize_style=False,
        strip_style=False,
        strip_classes=False,
    )
    icon = fields.Char(string="Emoji")
    cover_image_id = fields.Many2one(
        comodel_name="knowledge.cover",
        string="Article Cover",
        index="btree_not_null",
        ondelete="set null",
    )
    cover_image_url = fields.Char(
        string="Cover Image URL", related="cover_image_id.attachment_url", readonly=True
    )
    cover_image_position = fields.Float(string="Cover Vertical Offset", default=50.0)
    is_locked = fields.Boolean(string="Locked", default=False)
    full_width = fields.Boolean(string="Full Width", default=False)
    article_url = fields.Char(string="Article URL", compute="_calc_article_url", readonly=True)

    internal_permission = fields.Selection(
        selection=PERMISSION_VALUES, string="Internal Permission"
    )
    inherited_permission = fields.Selection(
        selection=PERMISSION_VALUES,
        string="Inherited Permission",
        compute="_calc_inherited_perm",
        compute_sudo=True,
        recursive=True,
        store=True,
        index=True,
    )
    inherited_permission_parent_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Permission Origin Article",
        compute="_calc_inherited_perm",
        compute_sudo=True,
        recursive=True,
        store=True,
        ondelete="set null",
    )
    article_member_ids = fields.One2many(
        comodel_name="knowledge.article.member",
        inverse_name="article_id",
        string="Members",
        copy=True,
    )

    user_has_access = fields.Boolean(
        string="Has Access",
        compute="_calc_effective_user_perms",
        search="_filter_readable_articles",
    )
    user_has_access_parent_path = fields.Boolean(
        string="Has Ancestor Access",
        compute="_calc_ancestor_path_access",
        recursive=True,
    )
    user_has_write_access = fields.Boolean(
        string="Has Write Access",
        compute="_calc_effective_user_perms",
        search="_filter_writable_articles",
    )
    user_can_read = fields.Boolean(string="Can Read", compute="_calc_effective_user_perms")
    user_can_write = fields.Boolean(string="Can Edit", compute="_calc_effective_user_perms")
    user_permission = fields.Selection(
        selection=PERMISSION_VALUES,
        string="Effective Permission",
        compute="_calc_effective_user_perms",
    )

    parent_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Parent Article",
        tracking=30,
        index=True,
        ondelete="cascade",
    )
    parent_emoji = fields.Char(string="Parent Emoji", related="parent_id.icon", readonly=True)
    parent_path = fields.Char(string="Parent Path", index=True)
    child_ids = fields.One2many(
        comodel_name="knowledge.article",
        inverse_name="parent_id",
        string="Child Articles",
        copy=True,
    )
    has_item_parent = fields.Boolean(
        string="Parent Is Item", related="parent_id.is_article_item", readonly=True
    )
    has_item_children = fields.Boolean(string="Has Item Children", compute="_calc_child_kind_flags")
    has_article_children = fields.Boolean(
        string="Has Article Children", compute="_calc_child_kind_flags"
    )
    is_desynchronized = fields.Boolean(string="Desynchronized", default=False)
    sequence = fields.Integer(string="Sequence", default=0)

    root_article_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Menu Article",
        compute="_calc_root_article",
        compute_sudo=True,
        recursive=True,
        store=True,
        index=True,
        tracking=10,
        ondelete="cascade",
    )
    root_article_emoji = fields.Char(
        string="Root Emoji", related="root_article_id.icon", readonly=True
    )
    is_article_item = fields.Boolean(string="Is Item", index=True, default=False)
    stage_id = fields.Many2one(
        comodel_name="knowledge.article.stage",
        string="Item Stage",
        compute="_calc_default_item_stage",
        store=True,
        readonly=False,
        tracking=True,
        group_expand="_expand_item_stages",
        domain="[('parent_id', '=', parent_id)]",
        ondelete="restrict",
    )
    category = fields.Selection(
        selection=CATEGORY_VALUES,
        string="Section",
        compute="_calc_section_category",
        compute_sudo=True,
        store=True,
        index=True,
    )

    last_edition_uid = fields.Many2one(
        comodel_name="res.users",
        string="Last Edited by",
        index="btree_not_null",
        readonly=True,
        copy=False,
    )
    last_edition_date = fields.Datetime(string="Last Edit Date", readonly=True, copy=False)
    last_edition_user_avatar = fields.Image(
        string="Last Editor Avatar", related="last_edition_uid.avatar_128", readonly=True
    )
    last_edition_user_name = fields.Char(
        string="Last Editor Name",
        compute="_calc_last_edition_user_name",
        compute_sudo=True,
        readonly=True,
    )
    summary = fields.Text(string="Summary", compute="_calc_plain_summary")

    is_user_favorite = fields.Boolean(
        string="Favorite",
        compute="_calc_current_user_fav",
        inverse="_apply_current_user_fav",
        search="_filter_user_favorites",
    )
    user_favorite_sequence = fields.Integer(
        string="User Favorite Sequence", compute="_calc_current_user_fav"
    )
    favorite_ids = fields.One2many(
        comodel_name="knowledge.article.favorite",
        inverse_name="article_id",
        string="Favorites",
        copy=False,
    )
    favorite_count = fields.Integer(
        string="Favorite Count", compute="_calc_favorite_total", store=True, default=0
    )

    is_article_visible_by_everyone = fields.Boolean(
        string="Visible to Everyone",
        compute="_calc_everyone_visibility",
        recursive=True,
        store=True,
        readonly=False,
        default=True,
    )
    is_article_visible = fields.Boolean(
        string="Visible in Sidebar",
        compute="_calc_sidebar_visibility",
        search="_filter_sidebar_visible",
    )

    to_delete = fields.Boolean(string="Trashed", default=False, tracking=100)
    deletion_date = fields.Date(string="Deletion Date", compute="_calc_trash_expiry_date")

    article_properties_definition = fields.PropertiesDefinition(
        string="Article Properties Definition"
    )
    article_properties = fields.Properties(
        string="Properties",
        definition="parent_id.article_properties_definition",
        copy=True,
        precompute=False,
    )

    is_listed_in_templates_gallery = fields.Boolean(
        string="Listed in Template Gallery", default=False
    )
    is_template = fields.Boolean(string="Is Built-in Template", default=False, index=True)
    template_body = fields.Html(string="Template Body", translate=True, sanitize=False)
    template_category_id = fields.Many2one(
        comodel_name="knowledge.article.template.category",
        string="Template Category",
        compute="_calc_template_category",
        recursive=True,
        store=True,
        readonly=False,
        ondelete="set null",
    )
    template_category_sequence = fields.Integer(
        string="Template Category Sequence",
        related="template_category_id.sequence",
        store=True,
        readonly=True,
    )
    template_description = fields.Char(string="Template Description", translate=True)
    template_name = fields.Char(string="Template Name", translate=True)
    template_preview = fields.Html(
        string="Template Preview", compute="_calc_template_preview_html", sanitize=False
    )
    template_sequence = fields.Integer(string="Template Sequence", default=0)
    template_child_default_create = fields.Boolean(string="Create Child by Default", default=True)
    origin_template_id = fields.Many2one(
        comodel_name="knowledge.article", string="Origin Template", ondelete="set null"
    )

    # SQL Constraints
    _constraint_root_perm = models.Constraint(
        "CHECK(parent_id IS NOT NULL OR internal_permission IS NOT NULL OR is_template = TRUE)",
        "Root articles must specify an explicit internal permission.",
    )
    _constraint_desync_perm = models.Constraint(
        "CHECK(is_desynchronized = FALSE OR internal_permission IS NOT NULL)",
        "Desynchronized articles must define an explicit internal permission.",
    )
    _constraint_root_sync = models.Constraint(
        "CHECK(parent_id IS NOT NULL OR is_desynchronized = FALSE)",
        "Root articles cannot be marked as desynchronized.",
    )
    _constraint_item_parent = models.Constraint(
        "CHECK(is_article_item = FALSE OR parent_id IS NOT NULL)",
        "An Article Item must belong to a parent article.",
    )
    _constraint_trash_archived = models.Constraint(
        "CHECK(to_delete = FALSE OR active = FALSE)",
        "Trashed articles must be archived.",
    )
    _check_template_category_on_root = models.Constraint(
        "CHECK(is_template = FALSE OR parent_id IS NOT NULL OR template_category_id IS NOT NULL)",
        "Root templates must belong to a template category.",
    )
    _check_template_name_required = models.Constraint(
        "CHECK(is_template = FALSE OR template_name IS NOT NULL)",
        "Templates must have a template name.",
    )

    def init(self):
        super().init()
        self._init_fts_config()

    @api.model
    def _init_fts_config(self):
        cr = self.env.cr
        cr.execute("SELECT 1 FROM pg_ts_dict WHERE dictname = 'knowledge_dictionary'")
        if not cr.fetchone():
            cr.execute(
                "CREATE TEXT SEARCH DICTIONARY knowledge_dictionary (TEMPLATE = pg_catalog.simple)"
            )
        cr.execute("SELECT 1 FROM pg_ts_config WHERE cfgname = 'knowledge_config'")
        if not cr.fetchone():
            cr.execute(
                "CREATE TEXT SEARCH CONFIGURATION knowledge_config (PARSER = pg_catalog.default)"
            )
            cr.execute(
                """
                ALTER TEXT SEARCH CONFIGURATION knowledge_config
                ALTER MAPPING FOR
                    asciiword, word, numword,
                    asciihword, hword, numhword,
                    hword_asciipart, hword_part, hword_numpart,
                    email, url, url_path, host, file,
                    int, uint, float, sfloat, version
                WITH knowledge_dictionary
                """
            )
        cr.execute(
            """
            CREATE INDEX IF NOT EXISTS knowledge_article__body_index
            ON knowledge_article
            USING gin (to_tsvector('knowledge_config', COALESCE(body, '')))
            """
        )

    @api.model
    def _get_versioned_fields(self):
        return ["body"]

    @api.model
    def _get_portal_write_fields_allowlist(self, is_private=False):
        if is_private:
            return PORTAL_BASE_WRITE_FIELDS | PORTAL_PRIVATE_EXTRA_FIELDS
        return PORTAL_BASE_WRITE_FIELDS

    # ------------------------------------------------------------------
    # Compute methods
    # ------------------------------------------------------------------

    @api.depends("name", "icon", "is_template", "template_name")
    def _compute_display_name(self):
        for article in self:
            title = (article.template_name if article.is_template else article.name) or _(
                "Untitled"
            )
            if article.icon:
                article.display_name = f"{article.icon} {title}"
            else:
                article.display_name = title

    def _calc_article_url(self):
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url") or ""
        base_url = base_url.rstrip("/")
        for article in self:
            article.article_url = (
                f"{base_url}/knowledge/article/{article.id}" if article.id else False
            )

    @api.depends("parent_id", "parent_id.root_article_id")
    def _calc_root_article(self):
        for article in self:
            if not article.parent_id:
                article.root_article_id = article
                continue
            visited = {article.id} if article.id else set()
            node = article.parent_id
            while node:
                if node.id and node.id in visited:
                    raise ValidationError(_("Circular article hierarchies are not allowed."))
                if node.id:
                    visited.add(node.id)
                if not node.parent_id:
                    break
                node = node.parent_id
            article.root_article_id = node or article

    @api.depends(
        "parent_id",
        "parent_id.inherited_permission",
        "parent_id.inherited_permission_parent_id",
        "internal_permission",
        "is_desynchronized",
        "is_template",
    )
    def _calc_inherited_perm(self):
        for article in self:
            if article.is_template:
                article.inherited_permission = "read"
                article.inherited_permission_parent_id = False
            elif article.internal_permission:
                article.inherited_permission = article.internal_permission
                article.inherited_permission_parent_id = False
            elif article.parent_id and not article.is_desynchronized:
                article.inherited_permission = article.parent_id.inherited_permission
                article.inherited_permission_parent_id = (
                    article.parent_id.inherited_permission_parent_id or article.parent_id
                )
            else:
                article.inherited_permission = "none"
                article.inherited_permission_parent_id = False

    @api.depends(
        "root_article_id",
        "root_article_id.internal_permission",
        "root_article_id.article_member_ids",
        "root_article_id.article_member_ids.permission",
        "is_template",
    )
    def _calc_section_category(self):
        for article in self:
            if article.is_template:
                article.category = "workspace"
                continue
            root = article.root_article_id or article
            if root.internal_permission and root.internal_permission != "none":
                article.category = "workspace"
            else:
                active_members = root.article_member_ids.filtered(lambda m: m.permission != "none")
                article.category = "shared" if len(active_members) > 1 else "private"

    def _recompute_tree_categories(self):
        if not self:
            return
        roots = self.mapped("root_article_id") | self.filtered(lambda a: not a.parent_id)
        if not roots:
            return
        all_in_trees = (
            self.sudo()
            .with_context(active_test=False)
            .search([("root_article_id", "in", roots.ids)])
        )
        all_in_trees._calc_section_category()

    @api.depends(
        "parent_id",
        "parent_id.is_article_visible_by_everyone",
        "root_article_id.is_article_visible_by_everyone",
        "category",
    )
    def _calc_everyone_visibility(self):
        for article in self:
            if article.category != "workspace":
                article.is_article_visible_by_everyone = False
            elif article.parent_id:
                article.is_article_visible_by_everyone = (
                    article.parent_id.is_article_visible_by_everyone
                )
            elif article.is_article_visible_by_everyone is None:
                article.is_article_visible_by_everyone = True

    def _enforce_workspace_only_visibility(self):
        """Synchronise the visible-by-everyone flag across the affected trees.

        Only Workspace articles may stay visible to everyone; descendants of a
        Workspace root inherit the root flag, while Shared/Private articles are
        always forced off.
        """
        if not self or self.env.context.get("knowledge_skip_visible_sync"):
            return
        roots = self.mapped("root_article_id") | self.filtered(lambda a: not a.parent_id)
        articles = (
            self.sudo()
            .with_context(active_test=False)
            .search([("root_article_id", "in", roots.ids)])
            | roots.sudo().with_context(active_test=False)
        )
        before = {a.id: bool(a.is_article_visible_by_everyone) for a in articles}
        ordered = articles.sorted(lambda a: (a.parent_path or "", a.id))
        values = {}
        for article in ordered:
            if article.category != "workspace":
                value = False
            elif article.parent_id:
                value = bool(values.get(article.parent_id.id, False))
            else:
                value = bool(before.get(article.id, True))
            values[article.id] = value
        for article in ordered:
            value = values[article.id]
            if value != before.get(article.id):
                article.sudo().with_context(
                    knowledge_skip_visible_sync=True,
                    knowledge_skip_writer_check=True,
                    knowledge_bypass_lock=True,
                ).write({"is_article_visible_by_everyone": value})

    def _calc_child_kind_flags(self):
        if not self.ids:
            for article in self:
                article.has_item_children = False
                article.has_article_children = False
            return
        groups = self.env["knowledge.article"]._read_group(
            [("parent_id", "in", self.ids), ("active", "=", True)],
            ["parent_id", "is_article_item"],
            ["__count"],
        )
        item_parents = set()
        article_parents = set()
        for parent, is_item, count in groups:
            if parent and count:
                if is_item:
                    item_parents.add(parent.id)
                else:
                    article_parents.add(parent.id)
        for article in self:
            article.has_item_children = article.id in item_parents
            article.has_article_children = article.id in article_parents

    @api.depends("parent_id", "is_article_item")
    def _calc_default_item_stage(self):
        for article in self:
            if not article.is_article_item or not article.parent_id:
                article.stage_id = False
                continue
            if article.stage_id and article.stage_id.parent_id == article.parent_id:
                continue
            first_stage = (
                self.env["knowledge.article.stage"]
                .sudo()
                .search(
                    [("parent_id", "=", article.parent_id.id)],
                    order="sequence asc, id asc",
                    limit=1,
                )
            )
            article.stage_id = first_stage

    @api.model
    def _expand_item_stages(self, stages, domain):
        parent_id = self.env.context.get("default_parent_id") or self.env.context.get("active_id")
        if not parent_id:
            for term in domain or []:
                if (
                    isinstance(term, (list, tuple))
                    and len(term) == 3
                    and term[0] == "parent_id"
                    and term[1] == "="
                ):
                    parent_id = term[2]
                    break
        if parent_id:
            return self.env["knowledge.article.stage"].search(
                [("parent_id", "=", int(parent_id))],
                order="sequence asc, id asc",
            )
        return stages

    def _order_field_to_sql(self, table, field_expr, direction, nulls):
        if field_expr == "is_user_favorite":
            return SQL(
                "EXISTS (SELECT 1 FROM knowledge_article_favorite kfav "
                "WHERE kfav.article_id = %s AND kfav.user_id = %s) %s %s",
                table.id,
                self.env.uid,
                direction,
                nulls,
            )
        if field_expr == "user_favorite_sequence":
            return SQL(
                "COALESCE((SELECT MIN(kfav.sequence) FROM knowledge_article_favorite kfav "
                "WHERE kfav.article_id = %s AND kfav.user_id = %s), 2147483647) %s %s",
                table.id,
                self.env.uid,
                direction,
                nulls,
            )
        return super()._order_field_to_sql(table, field_expr, direction, nulls)

    @api.depends("last_edition_uid", "last_edition_uid.name")
    def _calc_last_edition_user_name(self):
        for article in self:
            article.last_edition_user_name = article.last_edition_uid.name or False

    @api.depends("body")
    def _calc_plain_summary(self):
        for article in self:
            if not article.body:
                article.summary = ""
                continue
            try:
                root = lxml_html.fromstring(f"<div>{article.body}</div>")
                for embedded in root.xpath("//*[@data-embedded]"):
                    parent = embedded.getparent()
                    if parent is not None:
                        parent.remove(embedded)
                text = " ".join(
                    chunk.strip() for chunk in root.itertext() if chunk and chunk.strip()
                )
            except Exception:
                text = " ".join(html2plaintext(article.body or "").split())
            if len(text) > 100:
                article.summary = text[:100].rstrip() + "..."
            else:
                article.summary = text

    @api.depends("favorite_ids")
    def _calc_favorite_total(self):
        if not self.ids:
            for article in self:
                article.favorite_count = 0
            return
        counts = dict(
            self.env["knowledge.article.favorite"]
            .sudo()
            ._read_group(
                [("article_id", "in", self.ids)],
                ["article_id"],
                ["__count"],
            )
        )
        for article in self:
            article.favorite_count = counts.get(article, 0)

    def _recompute_favorite_count(self):
        self._calc_favorite_total()

    @api.depends_context("uid")
    @api.depends("favorite_ids.user_id", "favorite_ids.sequence")
    def _calc_current_user_fav(self):
        favs = (
            self.env["knowledge.article.favorite"]
            .sudo()
            .search([("user_id", "=", self.env.uid), ("article_id", "in", self.ids)])
        )
        fav_map = {f.article_id.id: f.sequence for f in favs}
        for article in self:
            if article.id in fav_map:
                article.is_user_favorite = True
                article.user_favorite_sequence = fav_map[article.id]
            else:
                article.is_user_favorite = False
                article.user_favorite_sequence = 0

    def _apply_current_user_fav(self):
        Favorite = self.env["knowledge.article.favorite"]
        for article in self:
            existing = Favorite.search(
                [("article_id", "=", article.id), ("user_id", "=", self.env.uid)],
                limit=1,
            )
            if article.is_user_favorite and not existing:
                Favorite.create({"article_id": article.id, "user_id": self.env.uid})
            elif not article.is_user_favorite and existing:
                existing.unlink()

    def _filter_user_favorites(self, operator, value):
        fav_ids = (
            self.env["knowledge.article.favorite"]
            .sudo()
            .search([("user_id", "=", self.env.uid)])
            .mapped("article_id")
            .ids
        )
        want_fav = _want_true(operator, value)
        return [("id", "in" if want_fav else "not in", fav_ids)]

    @api.depends("to_delete", "write_date")
    def _calc_trash_expiry_date(self):
        days = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int(
                "knowledge.knowledge_article_trash_limit_days",
                DEFAULT_TRASH_LIMIT_DAYS,
            )
        )
        for article in self:
            if article.to_delete and article.write_date:
                article.deletion_date = (article.write_date + timedelta(days=days)).date()
            else:
                article.deletion_date = False

    @api.depends("parent_id", "parent_id.template_category_id")
    def _calc_template_category(self):
        for article in self:
            if article.is_template and article.parent_id:
                article.template_category_id = article.parent_id.template_category_id

    @api.depends("template_body", "body", "is_template")
    def _calc_template_preview_html(self):
        for article in self:
            article.template_preview = (
                article.template_body if article.is_template else article.body
            )

    # ------------------------------------------------------------------
    # Permission resolution engine (R1 & R4)
    # ------------------------------------------------------------------

    def _get_effective_members_map(self):
        """Return effective members keyed by partner_id for a single article."""
        self.ensure_one()
        chain = []
        node = self.sudo()
        seen = set()
        while node and node.id not in seen:
            seen.add(node.id)
            chain.append(node)
            if node.is_desynchronized or not node.parent_id:
                break
            node = node.parent_id
        # Walk from topmost boundary down to self so closer ancestors override further ones
        effective = {}
        for ancestor in reversed(chain):
            for member in ancestor.article_member_ids:
                effective[member.partner_id.id] = {
                    "permission": member.permission,
                    "member_id": member.id,
                    "origin_article_id": ancestor.id,
                    "origin_article_name": ancestor.display_name,
                }
        return effective

    @api.model
    def _query_user_effective_permissions(self, article_ids=None, user=None):
        """Compute effective permission per article ID via recursive SQL CTE."""
        user = user or self.env.user
        is_public = user._is_public()
        if is_public:
            return {}
        self.env["knowledge.article"].flush_model()
        self.env["knowledge.article.member"].flush_model()
        is_internal = not user.share
        partner_id = user.partner_id.id
        is_system = user.has_group("base.group_system")

        sql = """
            WITH RECURSIVE eff AS (
                SELECT
                    a.id,
                    a.is_template,
                    a.internal_permission::text AS eff_internal,
                    m.permission::text AS eff_member
                FROM knowledge_article a
                LEFT JOIN knowledge_article_member m
                    ON m.article_id = a.id AND m.partner_id = %(partner_id)s
                WHERE a.parent_id IS NULL OR COALESCE(a.is_desynchronized, FALSE) = TRUE

                UNION ALL

                SELECT
                    c.id,
                    c.is_template,
                    COALESCE(c.internal_permission::text, eff.eff_internal) AS eff_internal,
                    COALESCE(m.permission::text, eff.eff_member) AS eff_member
                FROM knowledge_article c
                JOIN eff ON c.parent_id = eff.id
                LEFT JOIN knowledge_article_member m
                    ON m.article_id = c.id AND m.partner_id = %(partner_id)s
                WHERE COALESCE(c.is_desynchronized, FALSE) = FALSE
            )
            SELECT id, is_template, eff_internal, eff_member
            FROM eff
        """
        params = {"partner_id": partner_id}
        if article_ids is not None:
            if not article_ids:
                return {}
            sql += " WHERE id = ANY(%(ids)s)"
            params["ids"] = list(article_ids)

        self.env.cr.execute(sql, params)
        result = {}
        for art_id, is_template, eff_internal, eff_member in self.env.cr.fetchall():
            if is_template:
                if is_system:
                    result[art_id] = "write"
                elif is_internal:
                    result[art_id] = "read"
                else:
                    result[art_id] = "none"
            elif is_internal:
                result[art_id] = eff_member if eff_member is not None else (eff_internal or "none")
            else:
                result[art_id] = eff_member if eff_member is not None else "none"
        return result

    @api.depends_context("uid")
    @api.depends(
        "inherited_permission",
        "internal_permission",
        "is_desynchronized",
        "parent_id",
        "article_member_ids.permission",
        "article_member_ids.partner_id",
        "is_template",
    )
    def _calc_effective_user_perms(self):
        user = self.env.user
        is_public = user._is_public()
        is_system = self.env.su or user.has_group("base.group_system")
        is_regular_internal = (not user.share) and user.has_group("base.group_user_regular")
        is_light_internal = (not user.share) and not is_regular_internal and not is_system
        is_portal = user.share and not is_public

        persisted_ids = [a.id for a in self if isinstance(a.id, int)]
        perm_map = (
            self._query_user_effective_permissions(article_ids=persisted_ids, user=user)
            if persisted_ids
            else {}
        )

        for article in self:
            if is_public:
                article.user_permission = False
                article.user_has_access = False
                article.user_has_write_access = False
                article.user_can_read = False
                article.user_can_write = False
                continue

            if isinstance(article.id, int):
                eff = perm_map.get(article.id, "none")
            else:
                # Unsaved record fallback
                eff = "write" if not is_light_internal else "read"

            article.user_permission = eff
            has_read = eff in ("read", "write")
            has_write = eff == "write"
            article.user_has_access = has_read
            article.user_has_write_access = has_write

            is_tpl = bool(article.sudo().is_template)
            if is_system:
                article.user_can_read = True
                article.user_can_write = True
            elif is_light_internal:
                article.user_can_read = has_read
                article.user_can_write = False
            elif is_portal:
                article.user_can_read = has_read
                article.user_can_write = has_write and not is_tpl
            else:
                article.user_can_read = has_read
                article.user_can_write = has_write and not is_tpl

    @api.depends("parent_id", "parent_id.user_has_access_parent_path", "user_has_access")
    def _calc_ancestor_path_access(self):
        for article in self:
            if not article.user_has_access:
                article.user_has_access_parent_path = False
            elif article.parent_id:
                article.user_has_access_parent_path = article.parent_id.user_has_access_parent_path
            else:
                article.user_has_access_parent_path = True

    def _filter_readable_articles(self, operator, value):
        if operator in ("in", "not in") and hasattr(value, "__iter__"):
            vals = set(value)
            if True in vals and False in vals:
                return [(1, "=", 1)] if operator == "in" else [(0, "=", 1)]
        want = _want_true(operator, value)
        if self.env.su or self.env.user.has_group("base.group_system"):
            return [(1, "=", 1)] if want else [(0, "=", 1)]
        perm_map = self._query_user_effective_permissions()
        allowed_ids = [aid for aid, perm in perm_map.items() if perm in ("read", "write")]
        return [("id", "in" if want else "not in", allowed_ids)]

    def _filter_writable_articles(self, operator, value):
        if operator in ("in", "not in") and hasattr(value, "__iter__"):
            vals = set(value)
            if True in vals and False in vals:
                return [(1, "=", 1)] if operator == "in" else [(0, "=", 1)]
        want = _want_true(operator, value)
        if self.env.su or self.env.user.has_group("base.group_system"):
            return [(1, "=", 1)] if want else [(0, "=", 1)]
        perm_map = self._query_user_effective_permissions()
        allowed_ids = [aid for aid, perm in perm_map.items() if perm == "write"]
        return [("id", "in" if want else "not in", allowed_ids)]

    @api.depends_context("uid")
    @api.depends(
        "is_article_visible_by_everyone",
        "category",
        "article_member_ids.partner_id",
        "article_member_ids.permission",
        "root_article_id.article_member_ids.partner_id",
        "root_article_id.article_member_ids.permission",
    )
    def _calc_sidebar_visibility(self):
        user = self.env.user
        partner_id = user.partner_id.id
        is_internal = not user.share and not user._is_public()
        member_art_ids = set(
            self.env["knowledge.article.member"]
            .sudo()
            .search([("partner_id", "=", partner_id), ("permission", "!=", "none")])
            .mapped("article_id")
            .ids
        )
        for article in self:
            if not article.user_has_access:
                article.is_article_visible = False
            elif (
                is_internal
                and article.is_article_visible_by_everyone
                and article.category == "workspace"
            ):
                article.is_article_visible = True
            else:
                root_id = article.root_article_id.id if article.root_article_id else article.id
                article.is_article_visible = (article.id in member_art_ids) or (
                    root_id in member_art_ids
                )

    def _filter_sidebar_visible(self, operator, value):
        user = self.env.user
        partner_id = user.partner_id.id
        is_internal = not user.share and not user._is_public()
        member_art_ids = (
            self.env["knowledge.article.member"]
            .sudo()
            .search([("partner_id", "=", partner_id), ("permission", "!=", "none")])
            .mapped("article_id")
            .ids
        )
        want = _want_true(operator, value)
        if is_internal:
            dom = [
                "|",
                "&",
                ("category", "=", "workspace"),
                ("is_article_visible_by_everyone", "=", True),
                "|",
                ("id", "in", member_art_ids),
                ("root_article_id", "in", member_art_ids),
            ]
        else:
            dom = [
                "|",
                ("id", "in", member_art_ids),
                ("root_article_id", "in", member_art_ids),
            ]
        if want:
            return ["&", ("user_has_access", "=", True), *dom]
        return ["!", "&", ("user_has_access", "=", True), *dom]

    # ------------------------------------------------------------------
    # Constraints (R2 & hierarchy guards)
    # ------------------------------------------------------------------

    @api.constrains("parent_id")
    def _check_parent_recursion(self):
        if self._has_cycle():
            raise ValidationError(_("Circular article hierarchies are not allowed."))

    @api.constrains("is_template", "parent_id")
    def _check_template_hierarchy(self):
        for article in self:
            if article.parent_id and bool(article.is_template) != bool(
                article.parent_id.is_template
            ):
                raise ValidationError(
                    _("Templates and regular articles cannot be nested inside each other.")
                )

    @api.constrains("stage_id", "parent_id")
    def _check_stage_parent(self):
        for article in self:
            if article.stage_id and article.stage_id.parent_id != article.parent_id:
                raise ValidationError(
                    _("An Article Item's stage must belong to its parent article.")
                )

    @api.constrains("internal_permission", "is_desynchronized", "article_member_ids", "parent_id")
    def _check_is_writable(self):
        if self.env.context.get("knowledge_skip_writer_check"):
            return
        for article in self.filtered(lambda a: a.active and not a.is_template):
            if article.inherited_permission == "write":
                continue
            effective = article.sudo()._get_effective_members_map()
            writers = [pid for pid, info in effective.items() if info["permission"] == "write"]
            if not writers:
                raise ValidationError(
                    _(
                        "Every restricted article must keep at least one editor ('%s').",
                        article.display_name,
                    )
                )

    # ------------------------------------------------------------------
    # ORM Overrides (create / write / copy / unlink / name_search)
    # ------------------------------------------------------------------

    def _validate_portal_write_vals(self, vals, is_private=False, is_create=False):
        if not self.env.user.share or self.env.su:
            return
        allowlist = set(self._get_portal_write_fields_allowlist(is_private=is_private))
        if is_create and is_private:
            allowlist |= {
                "internal_permission",
                "is_article_visible_by_everyone",
                "article_member_ids",
            }
        forbidden = set(vals.keys()) - allowlist
        if forbidden:
            raise AccessError(
                _(
                    "Portal users cannot modify restricted article fields: %s",
                    ", ".join(sorted(forbidden)),
                )
            )
        if is_create and is_private:
            if vals.get("internal_permission", "none") != "none":
                raise AccessError(_("Portal users may only create private root articles."))
            if "article_member_ids" in vals:
                cmds = vals["article_member_ids"]
                if (
                    len(cmds) != 1
                    or cmds[0][0] != 0
                    or cmds[0][2].get("partner_id") != self.env.user.partner_id.id
                    or cmds[0][2].get("permission") != "write"
                ):
                    raise AccessError(
                        _(
                            "Portal users may only assign themselves as writer "
                            "on a new private article."
                        )
                    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            self.browse().check_access("create")
        is_portal = self.env.user.share and not self.env.su
        is_admin = self.env.su or self.env.user.has_group("base.group_system")
        now = fields.Datetime.now()

        vals_list = [self._prepare_article_create_values(dict(v)) for v in vals_list]
        cover_ids = set()
        for vals in vals_list:
            cover_id = vals.get("cover_image_id")
            if cover_id is None:
                default_cover = self.default_get(["cover_image_id"]).get("cover_image_id")
                cover_id = default_cover
            if cover_id:
                cover_ids.add(int(cover_id))
        if cover_ids and not self.env.su:
            self.env["knowledge.cover"].browse(sorted(cover_ids)).check_access("read")
        for vals in vals_list:
            if vals.get("is_template") and not is_admin:
                raise AccessError(_("Only system administrators can create built-in templates."))

            # Extract leading emoji from name when icon not explicitly provided
            if vals.get("name") and not vals.get("icon"):
                emoji_char, clean_name = _split_leading_emoji(vals["name"])
                if emoji_char:
                    vals["icon"] = emoji_char
                    vals["name"] = clean_name

            parent_id = vals.get("parent_id")
            if parent_id:
                parent = self.browse(parent_id).sudo()
                if parent.is_article_item and not vals.get("is_template"):
                    raise ValidationError(
                        _(
                            "Cannot create an article beneath an Article Item. "
                            "Convert the target item to a regular article first."
                        )
                    )
                if not self.env.su and not parent.with_user(self.env.user).user_can_write:
                    raise AccessError(
                        _("You need edit rights on the parent article to create a sub-article.")
                    )

            if is_portal:
                is_private_create = (not parent_id) and vals.get(
                    "internal_permission", "none"
                ) == "none"
                if not parent_id and not is_private_create:
                    raise AccessError(_("Portal users cannot create Workspace root articles."))
                self._validate_portal_write_vals(vals, is_private=is_private_create, is_create=True)

            # Default root permission and creator write membership
            if not parent_id and not vals.get("is_template"):
                if not vals.get("internal_permission"):
                    vals["internal_permission"] = "none" if is_portal else "write"
                if vals["internal_permission"] == "none" and not vals.get("article_member_ids"):
                    vals["article_member_ids"] = [
                        (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"})
                    ]
                    vals.setdefault("is_article_visible_by_everyone", False)

            # Auto-sequence among siblings (R6)
            if "sequence" not in vals or vals.get("sequence") in (None, False):
                sibling = self.sudo().search(
                    [
                        ("parent_id", "=", parent_id or False),
                        ("is_template", "=", bool(vals.get("is_template"))),
                    ],
                    order="sequence desc",
                    limit=1,
                )
                vals["sequence"] = (sibling.sequence + 1) if sibling else 1

            # Initialize body with H1 title when omitted on regular articles
            if not vals.get("is_template") and not vals.get("body"):
                title = vals.get("name") or ""
                if title:
                    escaped = Markup.escape(title)
                    vals["body"] = f"<h1>{escaped}</h1><p><br></p>"
                else:
                    vals["body"] = "<h1><br></h1>"

            vals.setdefault("last_edition_uid", self.env.uid)
            vals.setdefault("last_edition_date", now)

        has_member_cmds = any(v.get("article_member_ids") for v in vals_list)
        if has_member_cmds and not self.env.su:
            records = super(KnowledgeArticle, self.sudo()).create(vals_list)
            records = records.with_user(self.env.user)
            records.flush_recordset()
            records.check_access("create")
        else:
            records = super().create(vals_list)
        return records

    def write(self, vals):
        is_admin = self.env.su or self.env.user.has_group("base.group_system")
        if any(a.is_template for a in self) and not is_admin:
            raise AccessError(_("Only system administrators can modify built-in templates."))

        if self.env.user.share and not self.env.su:
            for article in self:
                self._validate_portal_write_vals(
                    vals,
                    is_private=(article.category == "private"),
                    is_create=False,
                )

        # Lock guard on content fields
        locked_fields = {
            "name",
            "body",
            "icon",
            "cover_image_id",
            "cover_image_position",
            "article_properties",
        }
        if not self.env.context.get("knowledge_bypass_lock") and (set(vals) & locked_fields):
            if "is_locked" not in vals and any(a.is_locked for a in self):
                raise UserError(_("This article is locked. Unlock it before editing its content."))

        # Leading emoji extraction on single-title edit when icon is omitted
        write_vals = dict(vals)
        if "name" in write_vals and "icon" not in write_vals and write_vals["name"]:
            emoji_char, clean_name = _split_leading_emoji(write_vals["name"])
            if emoji_char:
                write_vals["icon"] = emoji_char
                write_vals["name"] = clean_name

        if "parent_id" in write_vals and write_vals["parent_id"]:
            target_parent = self.browse(write_vals["parent_id"]).sudo()
            if target_parent.is_article_item:
                raise ValidationError(
                    _(
                        "Cannot move an article under an Article Item. "
                        "Convert the target item into a regular article first."
                    )
                )

        if "body" in write_vals and not self.env.context.get("knowledge_skip_edition_tracking"):
            write_vals["last_edition_uid"] = self.env.uid
            write_vals["last_edition_date"] = fields.Datetime.now()

        if write_vals.get("cover_image_id") and not self.env.su:
            self.env["knowledge.cover"].browse(
                int(write_vals["cover_image_id"])
            ).check_access("read")

        if (
            "is_article_visible_by_everyone" in write_vals
            and write_vals["is_article_visible_by_everyone"]
            and not self.env.context.get("knowledge_skip_visible_sync")
        ):
            # Visibility to everyone is a Workspace-only flag.
            if any(
                (a.category or "workspace") != "workspace"
                or (not a.parent_id and "internal_permission" in write_vals)
                for a in self
            ):
                write_vals = dict(write_vals)
                write_vals["is_article_visible_by_everyone"] = False

        res = super().write(write_vals)

        if "sequence" in write_vals and not self.env.context.get("knowledge_skip_resequence"):
            self._resolve_sequence_collisions()
        if "internal_permission" in write_vals or "parent_id" in write_vals:
            self.sudo()._recompute_tree_categories()
        if (
            not self.env.context.get("knowledge_skip_visible_sync")
            and (
                "internal_permission" in write_vals
                or "parent_id" in write_vals
                or "is_desynchronized" in write_vals
                or "article_member_ids" in write_vals
                or "is_article_visible_by_everyone" in write_vals
            )
        ):
            self.sudo()._enforce_workspace_only_visibility()
        return res

    def _resolve_sequence_collisions(self):
        """Ensure siblings after a written sequence shift cleanly so newest write wins (R6)."""
        for article in self:
            siblings = self.sudo().search(
                [
                    ("parent_id", "=", article.parent_id.id if article.parent_id else False),
                    ("id", "!=", article.id),
                    ("is_template", "=", article.is_template),
                    ("sequence", ">=", article.sequence),
                ],
                order="sequence asc, id asc",
            )
            if not siblings or siblings[0].sequence > article.sequence:
                continue
            expected = article.sequence + 1
            for sib in siblings:
                if sib.sequence < expected:
                    sib.with_context(knowledge_skip_resequence=True).write({"sequence": expected})
                expected = sib.sequence + 1

    def copy(self, default=None):
        copied = self.copy_batch(default=default)
        return copied

    def copy_batch(self, default=None):
        """Duplicate articles alongside property definitions, stages, and Article Items (R9)."""
        default = dict(default or {})
        created = self.env["knowledge.article"]
        for article in self:
            can_write_parent = bool(article.parent_id and article.parent_id.user_can_write)
            copy_vals = dict(default)
            if "name" not in copy_vals:
                copy_vals["name"] = _("%s (copy)", article.name or _("Untitled"))
            if "parent_id" not in copy_vals:
                if can_write_parent:
                    copy_vals["parent_id"] = article.parent_id.id
                else:
                    copy_vals["parent_id"] = False
                    copy_vals["internal_permission"] = "none"
                    copy_vals["is_article_visible_by_everyone"] = False
                    copy_vals["article_member_ids"] = [
                        (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"})
                    ]
            copy_vals.setdefault("child_ids", [])
            if copy_vals.get("parent_id"):
                copy_vals.setdefault("article_member_ids", [])
            elif "article_member_ids" not in copy_vals:
                copy_vals["internal_permission"] = "none"
                copy_vals["is_article_visible_by_everyone"] = False
                copy_vals["article_member_ids"] = [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"})
                ]

            new_article = super(KnowledgeArticle, article.sudo()).copy(copy_vals)
            id_map = {article.id: new_article.id}

            # Duplicate Kanban stages belonging to this article
            stage_map = {}
            old_stages = (
                self.env["knowledge.article.stage"]
                .sudo()
                .search(
                    [("parent_id", "=", article.id)],
                    order="sequence asc, id asc",
                )
            )
            for stg in old_stages:
                new_stg = stg.copy({"parent_id": new_article.id})
                stage_map[stg.id] = new_stg.id

            # Duplicate child Article Items
            old_items = article.sudo().child_ids.filtered(lambda c: c.is_article_item and c.active)
            for item in old_items:
                new_item = super(KnowledgeArticle, item).copy(
                    {
                        "name": item.name,
                        "parent_id": new_article.id,
                        "is_article_item": True,
                        "stage_id": stage_map.get(item.stage_id.id, False),
                        "child_ids": [],
                        "article_member_ids": [],
                        "internal_permission": False,
                        "is_desynchronized": False,
                    }
                )
                id_map[item.id] = new_item.id

            # Rewrite embedded view active_id/default_parent_id & strip history commit attrs
            if new_article.body:
                rewritten = _rewrite_embedded_ids(
                    new_article.body, id_map, parent_id=new_article.id
                )
                new_article.with_context(knowledge_skip_edition_tracking=True).write(
                    {"body": rewritten}
                )

            created |= new_article
        return created

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        emoji_char, clean_name = _split_leading_emoji(name)
        if emoji_char:
            domain = list(args or [])
            domain.append(("icon", "=", emoji_char))
            if clean_name:
                domain.append(("name", operator, clean_name))
            return [(rec.id, rec.display_name) for rec in self.search(domain, limit=limit)]
        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    # ------------------------------------------------------------------
    # Navigation & UI Actions
    # ------------------------------------------------------------------

    @api.model
    def _prepare_article_create_values(self, vals):
        return vals

    @api.model
    def _get_read_domain(self):
        return [("active", "=", True)]

    @api.model
    def _get_first_accessible_article(self):
        return self.search(
            self._get_read_domain()
            + [("is_template", "=", False), ("is_article_item", "=", False)],
            order="parent_id nulls first, sequence asc, id asc",
            limit=1,
        )

    def _get_accessible_root_ancestors(self):
        roots = self.env["knowledge.article"]
        for rec in self:
            top = rec
            seen = set()
            while top.parent_id and top.parent_id.id not in seen:
                seen.add(top.id)
                if not top.parent_id.sudo().active:
                    break
                if not self.search_count([("id", "=", top.parent_id.id)]):
                    break
                top = top.parent_id
            roots |= top
        return roots

    def action_home_page(self):
        """Resolve landing article: first active Favorite -> first visible root -> empty form."""
        user = self.env.user
        fav = self.env["knowledge.article.favorite"].search(
            [
                ("user_id", "=", user.id),
                ("is_article_active", "=", True),
                ("article_id.is_template", "=", False),
            ],
            order="sequence asc, id desc",
            limit=1,
        )
        article = (
            fav.article_id
            if fav and fav.article_id.user_has_access
            else self.env["knowledge.article"]
        )

        if not article:
            roots = self.search(
                [
                    ("parent_id", "=", False),
                    ("is_template", "=", False),
                    ("active", "=", True),
                    ("is_article_visible", "=", True),
                ],
                order="sequence asc, id asc",
            )
            # Prefer Workspace before Shared/Private, highest internal permission first
            perm_rank = {"write": 0, "read": 1, "none": 2, False: 3}
            cat_rank = {"workspace": 0, "shared": 1, "private": 2, False: 3}
            if roots:
                article = sorted(
                    roots,
                    key=lambda r: (
                        cat_rank.get(r.category, 3),
                        perm_rank.get(r.internal_permission, 3),
                        r.sequence,
                        r.id,
                    ),
                )[0]

        action = self.env["ir.actions.act_window"]._for_xml_id(
            "knowledge.knowledge_article_action_form"
        )
        if article:
            action["res_id"] = article.id
        else:
            action["res_id"] = False
        return action

    def action_redirect_to_parent(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "knowledge.knowledge_article_action_form"
        )
        action["res_id"] = self.parent_id.id if self.parent_id else self.id
        return action

    def action_set_lock(self):
        for article in self:
            if not article.user_can_write:
                raise AccessError(_("You need edit rights to lock or unlock this article."))
            article.with_context(knowledge_bypass_lock=True).write(
                {"is_locked": not article.is_locked}
            )
        return True

    def action_toggle_favorite(self):
        Favorite = self.env["knowledge.article.favorite"]
        for article in self:
            existing = Favorite.search(
                [("article_id", "=", article.id), ("user_id", "=", self.env.uid)],
                limit=1,
            )
            if existing:
                existing.unlink()
            else:
                Favorite.create({"article_id": article.id, "user_id": self.env.uid})
        return True

    def action_join(self):
        """Add current internal user as a member on a hidden visible-by-URL Workspace article."""
        self.ensure_one()
        if self.env.user.share:
            raise AccessError(_("Portal users cannot join hidden Workspace articles."))
        if not self.user_has_access_parent_path:
            raise AccessError(_("You do not have access to this article's ancestor path."))
        root = self.root_article_id or self
        existing = (
            self.env["knowledge.article.member"]
            .sudo()
            .search(
                [("article_id", "=", root.id), ("partner_id", "=", self.env.user.partner_id.id)],
                limit=1,
            )
        )
        perm = (
            self.inherited_permission if self.inherited_permission in ("read", "write") else "read"
        )
        if not existing:
            self.env["knowledge.article.member"].sudo().create(
                {
                    "article_id": root.id,
                    "partner_id": self.env.user.partner_id.id,
                    "permission": perm,
                }
            )
        return True

    def action_make_copy(self):
        self.ensure_one()
        new_article = self.copy_batch()
        return new_article.id

    def action_make_private_copy(self):
        self.ensure_one()
        new_article = self.copy_batch(
            default={
                "parent_id": False,
                "internal_permission": "none",
                "is_article_visible_by_everyone": False,
                "article_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"})
                ],
            }
        )
        return new_article.id

    @api.model
    def article_create(
        self,
        title=False,
        parent_id=False,
        is_private=False,
        is_article_item=False,
        article_properties=False,
    ):
        vals = {
            "name": title or False,
            "parent_id": parent_id or False,
            "is_article_item": bool(is_article_item),
        }
        if article_properties:
            vals["article_properties"] = article_properties
        if not parent_id:
            if is_private or self.env.user.share:
                vals["internal_permission"] = "none"
                vals["is_article_visible_by_everyone"] = False
                vals["article_member_ids"] = [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"})
                ]
            else:
                vals["internal_permission"] = "write"
                vals["is_article_visible_by_everyone"] = True
                vals["article_member_ids"] = [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"})
                ]
        article = self.create(vals)
        return article.id

    # ------------------------------------------------------------------
    # Permissions & Sharing Panel RPCs
    # ------------------------------------------------------------------

    def _desynchronize(self):
        """Snapshot inherited members and internal permission onto self and stop inheriting."""
        self.ensure_one()
        if not self.parent_id or self.is_desynchronized:
            return
        effective = self.sudo()._get_effective_members_map()
        existing_by_partner = {m.partner_id.id: m for m in self.sudo().article_member_ids}
        cmds = []
        for pid, info in effective.items():
            if pid not in existing_by_partner:
                cmds.append((0, 0, {"partner_id": pid, "permission": info["permission"]}))
        self.sudo().with_context(knowledge_skip_writer_check=True).write(
            {
                "is_desynchronized": True,
                "internal_permission": self.internal_permission
                or self.inherited_permission
                or "none",
                "article_member_ids": cmds,
            }
        )

    def get_permission_panel_members(self):
        """Return structured data powering the Share / Members popover."""
        self.ensure_one()
        effective = self.sudo()._get_effective_members_map()
        Partner = self.env["res.partner"].sudo()
        partners = Partner.browse(list(effective.keys()))
        partner_map = {p.id: p for p in partners}

        # Count writers to determine whether last-writer protection disables downgrading
        writer_ids = {pid for pid, info in effective.items() if info["permission"] == "write"}
        is_open_write = self.inherited_permission == "write"
        current_partner_id = self.env.user.partner_id.id
        is_internal_viewer = not self.env.user.share
        is_admin = self.env.user.has_group("base.group_system")

        rows = []
        for pid, info in effective.items():
            partner = partner_map.get(pid)
            if not partner:
                continue
            users = partner.user_ids.filtered(lambda u: u.active)
            is_partner_admin = any(u.has_group("base.group_system") for u in users)
            is_sole_writer = (not is_open_write) and (pid in writer_ids) and (len(writer_ids) == 1)
            based_on = False
            if info["origin_article_id"] != self.id:
                based_on = {
                    "id": info["origin_article_id"],
                    "name": info["origin_article_name"],
                }
            rows.append(
                {
                    "id": info["member_id"],
                    "partner_id": pid,
                    "partner_name": partner.name or "",
                    "partner_email": partner.email if is_internal_viewer else "",
                    "partner_share": bool(partner.partner_share),
                    "permission": info["permission"],
                    "is_current_user": pid == current_partner_id,
                    "is_admin": is_partner_admin,
                    "is_sole_writer": is_sole_writer,
                    "based_on": based_on,
                    "user_id": users[0].id if users else False,
                }
            )

        rows.sort(
            key=lambda r: (0 if r["is_current_user"] else 1, (r["partner_name"] or "").lower())
        )

        inherited_parent = False
        if self.inherited_permission_parent_id:
            inherited_parent = {
                "id": self.inherited_permission_parent_id.id,
                "name": self.inherited_permission_parent_id.display_name,
            }

        return {
            "article_id": self.id,
            "category": self.category,
            "is_root": not bool(self.parent_id),
            "parent_id": self.parent_id.id if self.parent_id else False,
            "parent_name": self.parent_id.display_name if self.parent_id else "",
            "is_desynchronized": bool(self.is_desynchronized),
            "internal_permission": self.inherited_permission or "none",
            "inherited_permission_parent": inherited_parent,
            "is_article_visible_by_everyone": bool(self.is_article_visible_by_everyone),
            "user_can_write": bool(self.user_can_write),
            "is_internal_user": is_internal_viewer,
            "is_admin_override": is_admin and self.user_permission != "write",
            "members": rows,
        }

    def set_internal_permission(self, permission):
        self.ensure_one()
        if self.env.user.share or not self.user_can_write:
            raise AccessError(
                _("You do not have permission to change General Access on this article.")
            )
        if permission not in ("write", "read", "none"):
            raise ValidationError(_("Invalid permission value."))

        perm_rank = {"none": 0, "read": 1, "write": 2}
        if self.parent_id and not self.is_desynchronized:
            parent_perm = self.parent_id.inherited_permission or "none"
            if perm_rank[permission] < perm_rank[parent_perm]:
                self._desynchronize()

        if permission != "write":
            effective = self.sudo()._get_effective_members_map()
            writers = [pid for pid, info in effective.items() if info["permission"] == "write"]
            if not writers:
                # Auto-add acting user as writer when restricting an open workspace article
                self.env["knowledge.article.member"].sudo().with_context(
                    knowledge_skip_writer_check=True
                ).create(
                    {
                        "article_id": self.id,
                        "partner_id": self.env.user.partner_id.id,
                        "permission": "write",
                    }
                )

        self.sudo().write({"internal_permission": permission})
        return True

    def set_is_article_visible_by_everyone(self, is_visible):
        self.ensure_one()
        if self.env.user.share or not self.user_can_write:
            raise AccessError(_("You do not have permission to change workspace visibility."))
        if self.parent_id:
            raise ValidationError(_("Workspace visibility can only be changed on root articles."))
        if not is_visible:
            # Ensure acting user retains visibility as a member
            existing = (
                self.env["knowledge.article.member"]
                .sudo()
                .search(
                    [
                        ("article_id", "=", self.id),
                        ("partner_id", "=", self.env.user.partner_id.id),
                    ],
                    limit=1,
                )
            )
            if not existing:
                self.env["knowledge.article.member"].sudo().create(
                    {
                        "article_id": self.id,
                        "partner_id": self.env.user.partner_id.id,
                        "permission": self.inherited_permission
                        if self.inherited_permission in ("read", "write")
                        else "write",
                    }
                )
        self.sudo().write({"is_article_visible_by_everyone": bool(is_visible)})
        return True

    def set_member_permission(self, member_id, permission):
        self.ensure_one()
        if self.env.user.share or not self.user_can_write:
            raise AccessError(_("You do not have permission to change member access."))
        if permission not in ("write", "read", "none"):
            raise ValidationError(_("Invalid permission value."))
        member = self.env["knowledge.article.member"].sudo().browse(int(member_id)).exists()
        if not member:
            raise UserError(_("Selected member record no longer exists."))

        perm_rank = {"none": 0, "read": 1, "write": 2}
        if member.article_id != self:
            if perm_rank[permission] < perm_rank[member.permission]:
                self._desynchronize()
            local = self.sudo().article_member_ids.filtered(
                lambda m: m.partner_id == member.partner_id
            )
            if local:
                local.write({"permission": permission})
            else:
                self.env["knowledge.article.member"].sudo().create(
                    {
                        "article_id": self.id,
                        "partner_id": member.partner_id.id,
                        "permission": permission,
                    }
                )
        else:
            member.write({"permission": permission})
        return True

    def remove_member(self, member_id):
        self.ensure_one()
        member = self.env["knowledge.article.member"].sudo().browse(int(member_id)).exists()
        if not member:
            return True
        is_self = member.partner_id == self.env.user.partner_id
        if not is_self and (self.env.user.share or not self.user_can_write):
            raise AccessError(_("You do not have permission to remove members from this article."))

        # Leaving one's sole Private article sends it to Trash
        if is_self and self.category == "private" and not self.parent_id:
            self.action_send_to_trash()
            return {"trashed": True}

        if member.article_id != self:
            self._desynchronize()
            local = self.sudo().article_member_ids.filtered(
                lambda m: m.partner_id == member.partner_id
            )
            if local:
                local.unlink()
        else:
            member.unlink()
        return {"trashed": False}

    def restore_article_access(self):
        """Re-synchronize a desynchronized child article with its parent permissions."""
        self.ensure_one()
        if self.env.user.share or not self.user_can_write:
            raise AccessError(_("You do not have permission to restore inherited access."))
        if not self.parent_id:
            return True
        parent_effective = self.parent_id.sudo()._get_effective_members_map()
        perm_rank = {"none": 0, "read": 1, "write": 2}
        to_remove = self.env["knowledge.article.member"].sudo()
        for member in self.sudo().article_member_ids:
            parent_info = parent_effective.get(member.partner_id.id)
            if parent_info:
                parent_perm = parent_info["permission"]
            elif member.partner_id.partner_share:
                parent_perm = "none"
            else:
                parent_perm = self.parent_id.inherited_permission or "none"
            if perm_rank.get(member.permission, 0) <= perm_rank.get(parent_perm, 0):
                to_remove |= member
        self.sudo().with_context(knowledge_skip_writer_check=True).write(
            {
                "is_desynchronized": False,
                "internal_permission": False,
            }
        )
        if to_remove:
            to_remove.with_context(knowledge_skip_writer_check=True).unlink()
        self.sudo()._recompute_tree_categories()
        return True

    def invite_members(self, partners, permission, message=False):
        """Add/update memberships, block escalation on unwritable children, and email invites."""
        self.ensure_one()
        if self.env.user.share or not self.user_can_write:
            raise AccessError(_("You do not have permission to invite members to this article."))
        if permission not in ("write", "read", "none"):
            raise ValidationError(_("Invalid permission level."))
        if isinstance(partners, (list, tuple)):
            partners = self.env["res.partner"].browse(partners)

        # Find descendants the inviter cannot write to so inviting on parent cannot escalate access
        descendants = (
            self.sudo()
            .with_context(active_test=False)
            .search([("id", "child_of", self.id), ("id", "!=", self.id)])
        )
        unwritable_descendants = descendants.filtered(
            lambda d: not d.with_user(self.env.user).user_can_write
        )

        Member = self.env["knowledge.article.member"].sudo()
        created_or_updated = Member
        for partner in partners:
            existing = Member.search(
                [("article_id", "=", self.id), ("partner_id", "=", partner.id)],
                limit=1,
            )
            if existing:
                existing.write({"permission": permission})
                member = existing
            else:
                member = Member.create(
                    {
                        "article_id": self.id,
                        "partner_id": partner.id,
                        "permission": permission,
                    }
                )
            created_or_updated |= member

            if permission != "none":
                for desc in unwritable_descendants:
                    desc_member = Member.search(
                        [("article_id", "=", desc.id), ("partner_id", "=", partner.id)],
                        limit=1,
                    )
                    if not desc_member:
                        Member.create(
                            {
                                "article_id": desc.id,
                                "partner_id": partner.id,
                                "permission": "none",
                            }
                        )

        if permission != "none":
            self._send_invite_mail(created_or_updated, message=message)
        return True

    def _send_invite_mail(self, members, message=False):
        self.ensure_one()
        template = self.env.ref("knowledge.knowledge_article_mail_invite", raise_if_not_found=False)
        if not template:
            return
        base_url = (self.env["ir.config_parameter"].sudo().get_str("web.base.url") or "").rstrip(
            "/"
        )
        for member in members:
            partner = member.partner_id
            if not partner.email:
                continue
            if partner.partner_share:
                invite_hash = member._get_invitation_hash()
                access_url = f"{base_url}/knowledge/article/invite/{member.id}/{invite_hash}"
            else:
                access_url = f"{base_url}/knowledge/article/{self.id}"
            body = self.env["ir.qweb"]._render(
                "knowledge.knowledge_article_mail_invite",
                {
                    "article": self,
                    "member": member,
                    "inviter": self.env.user,
                    "access_url": access_url,
                    "extra_message": message,
                    "permission_label": _("Write") if member.permission == "write" else _("Read"),
                },
            )
            self.env["mail.mail"].sudo().create(
                {
                    "subject": _(
                        "%s shared an article with you: %s", self.env.user.name, self.display_name
                    ),
                    "body_html": body,
                    "email_to": partner.email_formatted or partner.email,
                    "recipient_ids": [(4, partner.id)],
                    "auto_delete": True,
                }
            )

    # ------------------------------------------------------------------
    # Hierarchy Movement, Trash, Restore & Autovacuum
    # ------------------------------------------------------------------

    def _detach_unwritable_descendants(self):
        """Promote unwritable descendants to standalone roots preserving their effective access."""
        self.ensure_one()
        descendants = (
            self.sudo()
            .with_context(active_test=False)
            .search([("id", "child_of", self.id), ("id", "!=", self.id)])
        )
        unwritable = descendants.filtered(lambda d: not d.with_user(self.env.user).user_can_write)
        # Only detach topmost unwritable roots (whose parent is still writable)
        top_unwritable = unwritable.filtered(lambda d: d.parent_id not in unwritable)
        for node in top_unwritable:
            effective = node._get_effective_members_map()
            existing_pids = set(node.article_member_ids.mapped("partner_id").ids)
            cmds = [
                (0, 0, {"partner_id": pid, "permission": info["permission"]})
                for pid, info in effective.items()
                if pid not in existing_pids
            ]
            node.with_context(knowledge_skip_writer_check=True).write(
                {
                    "parent_id": False,
                    "is_desynchronized": False,
                    "internal_permission": node.inherited_permission or "none",
                    "article_member_ids": cmds,
                }
            )
        return descendants - unwritable

    def move_to(self, parent_id=False, before_article_id=False, category=False):
        """Move and/or resequence an article within or across visibility sections."""
        self.ensure_one()
        if not self.user_can_write:
            raise AccessError(_("You need edit rights to move this article."))

        target_parent = self.browse(int(parent_id)) if parent_id else self.env["knowledge.article"]
        if target_parent:
            if (
                target_parent.id == self.id
                or target_parent.parent_path
                and f"/{self.id}/" in f"/{target_parent.parent_path}"
            ):
                raise ValidationError(_("Circular article hierarchies are not allowed."))
            if target_parent.is_article_item:
                raise ValidationError(
                    _(
                        "Cannot move an article underneath an Article Item. "
                        "Convert the target item into a regular article first."
                    )
                )
            if not target_parent.user_can_write:
                raise AccessError(
                    _("You do not have edit rights on the destination parent article.")
                )

        if not target_parent and category == "shared":
            effective = self.sudo()._get_effective_members_map()
            active_members = {
                pid: info for pid, info in effective.items() if info["permission"] != "none"
            }
            if len(active_members) < 2:
                raise ValidationError(
                    _(
                        "A Shared root article requires at least two active members. "
                        "Share the article first."
                    )
                )

        if self.env.user.share and not target_parent and category in ("workspace", "shared"):
            raise AccessError(
                _("Portal users may only organize articles under Private or writable parents.")
            )

        # Compute target sequence
        new_sequence = self.sequence
        if before_article_id:
            before_art = self.sudo().browse(int(before_article_id)).exists()
            if before_art:
                new_sequence = before_art.sequence
        else:
            siblings = self.sudo().search(
                [
                    ("parent_id", "=", target_parent.id if target_parent else False),
                    ("id", "!=", self.id),
                    ("is_template", "=", False),
                ],
                order="sequence desc",
                limit=1,
            )
            new_sequence = (siblings.sequence + 1) if siblings else 1

        if target_parent:
            vals = {
                "parent_id": target_parent.id,
                "sequence": new_sequence,
                "is_desynchronized": False,
                "internal_permission": False,
            }
            if target_parent.category == "private":
                self._detach_unwritable_descendants()
                self.sudo().article_member_ids.with_context(
                    knowledge_skip_writer_check=True
                ).unlink()
            self.sudo().with_context(knowledge_skip_writer_check=True).write(vals)
        else:
            target_category = category or self.category or "workspace"
            if target_category == "private":
                writable_desc = self._detach_unwritable_descendants()
                (self | writable_desc).sudo().mapped("article_member_ids").with_context(
                    knowledge_skip_writer_check=True
                ).unlink()
                writable_desc.sudo().with_context(knowledge_skip_writer_check=True).write(
                    {"is_desynchronized": False, "internal_permission": False}
                )
                self.sudo().with_context(knowledge_skip_writer_check=True).write(
                    {
                        "parent_id": False,
                        "sequence": new_sequence,
                        "is_desynchronized": False,
                        "internal_permission": "none",
                        "is_article_visible_by_everyone": False,
                        "article_member_ids": [
                            (
                                0,
                                0,
                                {"partner_id": self.env.user.partner_id.id, "permission": "write"},
                            )
                        ],
                    }
                )
            elif target_category == "shared":
                self._detach_unwritable_descendants()
                effective = self.sudo()._get_effective_members_map()
                existing_pids = set(self.sudo().article_member_ids.mapped("partner_id").ids)
                cmds = [
                    (0, 0, {"partner_id": pid, "permission": info["permission"]})
                    for pid, info in effective.items()
                    if pid not in existing_pids and info["permission"] != "none"
                ]
                self.sudo().with_context(knowledge_skip_writer_check=True).write(
                    {
                        "parent_id": False,
                        "sequence": new_sequence,
                        "is_desynchronized": False,
                        "internal_permission": "none",
                        "is_article_visible_by_everyone": False,
                        "article_member_ids": cmds,
                    }
                )
            else:
                # Workspace root
                self.sudo().with_context(knowledge_skip_writer_check=True).write(
                    {
                        "parent_id": False,
                        "sequence": new_sequence,
                        "is_desynchronized": False,
                        "internal_permission": "write",
                        "is_article_visible_by_everyone": True,
                    }
                )
        self.sudo()._recompute_tree_categories()
        return True

    def action_send_to_trash(self):
        """Trash articles and writable descendants, detaching unwritable children and emailing."""
        trashed_top = self.env["knowledge.article"]
        all_trashed = self.env["knowledge.article"]
        for article in self:
            if not article.user_can_write:
                raise AccessError(
                    _("You need edit rights to move '%s' to Trash.", article.display_name)
                )
            if self.env.user.share and article.category != "private":
                raise AccessError(_("Portal users may only trash their own Private articles."))
            writable_desc = article._detach_unwritable_descendants()
            group = (article | writable_desc).sudo()
            group.with_context(knowledge_bypass_lock=True, knowledge_skip_writer_check=True).write(
                {"active": False, "to_delete": True}
            )
            trashed_top |= article
            all_trashed |= group

        if trashed_top:
            trashed_top._send_trash_notifications(all_trashed)
        return True

    def _send_trash_notifications(self, all_trashed):
        template = self.env.ref(
            "knowledge.knowledge_article_trash_notification", raise_if_not_found=False
        )
        if not template:
            return
        limit_days = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int(
                "knowledge.knowledge_article_trash_limit_days",
                DEFAULT_TRASH_LIMIT_DAYS,
            )
        )
        base_url = (self.env["ir.config_parameter"].sudo().get_str("web.base.url") or "").rstrip(
            "/"
        )
        # Gather internal member partners (excluding current actor)
        partner_articles = {}
        for art in self:
            effective = art.sudo()._get_effective_members_map()
            for pid, info in effective.items():
                if (
                    info["permission"] not in ("read", "write")
                    or pid == self.env.user.partner_id.id
                ):
                    continue
                partner_articles.setdefault(pid, self.env["knowledge.article"])
                partner_articles[pid] |= art

        Partner = self.env["res.partner"].sudo()
        for pid, arts in partner_articles.items():
            partner = Partner.browse(pid)
            if partner.partner_share or not partner.email:
                continue
            body = self.env["ir.qweb"]._render(
                "knowledge.knowledge_article_trash_notification",
                {
                    "actor": self.env.user,
                    "articles": arts.sudo(),
                    "limit_days": limit_days,
                    "trash_url": (
                        f"{base_url}/odoo/action-knowledge.knowledge_article_action_trashed"
                    ),
                },
            )
            self.env["mail.mail"].sudo().create(
                {
                    "subject": _("%s moved Knowledge articles to Trash", self.env.user.name),
                    "body_html": body,
                    "email_to": partner.email_formatted or partner.email,
                    "recipient_ids": [(4, partner.id)],
                    "auto_delete": True,
                }
            )

    def action_archive(self):
        for article in self:
            if not article.user_can_write:
                raise AccessError(_("You need edit rights to archive '%s'.", article.display_name))
            writable_desc = article._detach_unwritable_descendants()
            (article | writable_desc).sudo().with_context(
                knowledge_bypass_lock=True, knowledge_skip_writer_check=True
            ).write({"active": False})
        return True

    def action_unarchive(self):
        for article in self:
            if not article.user_can_write:
                raise AccessError(_("You need edit rights to restore '%s'.", article.display_name))
            parent = article.sudo().parent_id
            parent_still_trashed = bool(parent and not parent.active and parent.to_delete)
            if article.is_article_item and parent_still_trashed:
                raise ValidationError(
                    _(
                        "This Article Item cannot be restored while its parent article "
                        "is still in Trash. Restore the parent article first."
                    )
                )
            vals = {"active": True, "to_delete": False}
            if parent and not parent.active:
                # Promote restored article to a standalone root preserving effective access
                effective = article.sudo()._get_effective_members_map()
                existing_pids = set(article.sudo().article_member_ids.mapped("partner_id").ids)
                cmds = [
                    (0, 0, {"partner_id": pid, "permission": info["permission"]})
                    for pid, info in effective.items()
                    if pid not in existing_pids
                ]
                vals.update(
                    {
                        "parent_id": False,
                        "is_desynchronized": False,
                        "internal_permission": article.inherited_permission or "none",
                        "article_member_ids": cmds,
                    }
                )
            descendants = (
                self.sudo()
                .with_context(active_test=False)
                .search(
                    [
                        ("id", "child_of", article.id),
                        ("id", "!=", article.id),
                        ("active", "=", False),
                    ]
                )
            )
            writable_desc = descendants.filtered(
                lambda d: d.with_user(self.env.user).user_can_write
            )
            article.sudo().with_context(
                knowledge_bypass_lock=True, knowledge_skip_writer_check=True
            ).write(vals)
            if writable_desc:
                writable_desc.sudo().with_context(
                    knowledge_bypass_lock=True, knowledge_skip_writer_check=True
                ).write({"active": True, "to_delete": False})
        self.sudo()._recompute_tree_categories()
        return True

    @api.autovacuum
    def _gc_trashed_articles(self):
        days = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int(
                "knowledge.knowledge_article_trash_limit_days",
                DEFAULT_TRASH_LIMIT_DAYS,
            )
        )
        cutoff = fields.Datetime.now() - timedelta(days=days)
        expired = (
            self.sudo()
            .with_context(active_test=False)
            .search(
                [("to_delete", "=", True), ("write_date", "<", cutoff)],
                limit=100,
            )
        )
        if expired:
            expired.with_context(knowledge_skip_writer_check=True).unlink()

    # ------------------------------------------------------------------
    # Sidebar, Hierarchy & Full-Text Search RPCs (R5)
    # ------------------------------------------------------------------

    @api.model
    def _serialize_tree_article(self, article):
        return {
            "id": article.id,
            "name": article.name or "",
            "display_name": article.display_name,
            "icon": article.icon or False,
            "parent_id": article.parent_id.id if article.parent_id else False,
            "root_article_id": article.root_article_id.id
            if article.root_article_id
            else article.id,
            "category": article.category or "workspace",
            "sequence": article.sequence,
            "has_article_children": bool(article.has_article_children),
            "is_article_item": bool(article.is_article_item),
            "is_user_favorite": bool(article.is_user_favorite),
            "is_locked": bool(article.is_locked),
            "user_can_write": bool(article.user_can_write),
            "is_article_visible_by_everyone": bool(article.is_article_visible_by_everyone),
            "last_edition_uid": article.last_edition_uid.name if article.last_edition_uid else "",
            "last_edition_date": fields.Datetime.to_string(article.last_edition_date)
            if article.last_edition_date
            else False,
        }

    @api.model
    def get_sidebar_articles(
        self, unfolded_ids=None, unfolded_favorite_ids=None, active_article_id=None
    ):
        """Return sidebar sections and children for unfolded nodes."""
        unfolded_set = {int(i) for i in (unfolded_ids or []) if i}
        unfolded_fav_set = {int(i) for i in (unfolded_favorite_ids or []) if i}

        # Auto-unfold ancestor chain of active article
        if active_article_id:
            active_art = self.browse(int(active_article_id)).exists()
            if active_art and active_art.parent_path:
                for part in active_art.parent_path.split("/"):
                    if part.isdigit() and int(part) != active_art.id:
                        unfolded_set.add(int(part))

        favorites = self.env["knowledge.article.favorite"].search(
            [
                ("user_id", "=", self.env.uid),
                ("is_article_active", "=", True),
                ("article_id.is_template", "=", False),
            ],
            order="sequence asc, id desc",
        )
        fav_articles = favorites.mapped("article_id").filtered(lambda a: a.user_has_access)

        roots = self.search(
            [
                ("parent_id", "=", False),
                ("is_template", "=", False),
                ("is_article_item", "=", False),
                ("active", "=", True),
                ("is_article_visible", "=", True),
            ],
            order="sequence asc, id asc",
        )

        # Fetch children for all unfolded parent IDs (both main tree & favorites tree)
        all_unfolded = unfolded_set | unfolded_fav_set
        children_by_parent = {}
        if all_unfolded:
            child_articles = self.search(
                [
                    ("parent_id", "in", list(all_unfolded)),
                    ("is_template", "=", False),
                    ("is_article_item", "=", False),
                    ("active", "=", True),
                ],
                order="sequence asc, id asc",
            )
            for child in child_articles:
                children_by_parent.setdefault(child.parent_id.id, []).append(
                    self._serialize_tree_article(child)
                )

        workspace_roots = []
        shared_roots = []
        private_roots = []
        for root in roots:
            data = self._serialize_tree_article(root)
            if root.category == "workspace":
                workspace_roots.append(data)
            elif root.category == "shared":
                shared_roots.append(data)
            else:
                private_roots.append(data)

        return {
            "favorites": [self._serialize_tree_article(a) for a in fav_articles],
            "workspace": workspace_roots,
            "shared": shared_roots,
            "private": private_roots,
            "children_by_parent": children_by_parent,
            "unfolded_ids": list(unfolded_set),
        }

    @api.model
    def get_visible_articles(self, parent_id=False):
        domain = [
            ("parent_id", "=", int(parent_id) if parent_id else False),
            ("is_template", "=", False),
            ("is_article_item", "=", False),
            ("active", "=", True),
        ]
        if not parent_id:
            domain.append(("is_article_visible", "=", True))
        articles = self.search(domain, order="sequence asc, id asc")
        return [self._serialize_tree_article(a) for a in articles]

    def get_article_hierarchy(self):
        """Return ordered ancestor breadcrumb chain from root up to self."""
        self.ensure_one()
        chain = []
        if self.parent_path:
            ids = [int(p) for p in self.parent_path.split("/") if p.isdigit()]
            records = {r.id: r for r in self.sudo().browse(ids)}
            for aid in ids:
                rec = records.get(aid)
                if rec:
                    chain.append(
                        {
                            "id": rec.id,
                            "name": rec.name or _("Untitled"),
                            "icon": rec.icon or False,
                            "is_article_item": bool(rec.is_article_item),
                            "user_has_access": bool(rec.with_user(self.env.user).user_has_access),
                        }
                    )
        if not chain:
            chain.append(
                {
                    "id": self.id,
                    "name": self.name or _("Untitled"),
                    "icon": self.icon or False,
                    "is_article_item": bool(self.is_article_item),
                    "user_has_access": bool(self.user_has_access),
                }
            )
        return chain

    def get_valid_parent_options(self, search_term=""):
        """Return writable non-item, non-template articles that are neither self nor descendants."""
        self.ensure_one()
        excluded_ids = (
            self.sudo().with_context(active_test=False).search([("id", "child_of", self.id)]).ids
        )
        domain = [
            ("id", "not in", excluded_ids),
            ("is_template", "=", False),
            ("is_article_item", "=", False),
            ("active", "=", True),
            ("user_has_write_access", "=", True),
        ]
        if search_term:
            domain.append(("name", "ilike", search_term))
        candidates = self.search(domain, order="category asc, sequence asc, name asc", limit=200)
        return [
            {
                "id": a.id,
                "name": a.name or _("Untitled"),
                "display_name": a.display_name,
                "icon": a.icon or False,
                "category": a.category,
                "root_article_name": a.root_article_id.display_name if a.parent_id else "",
            }
            for a in candidates
        ]

    @api.model
    def get_user_sorted_articles(self, search_query="", limit=10, hidden_mode=False):
        return self.get_sorted_articles(
            search_query=search_query, limit=limit, hidden_mode=hidden_mode
        )

    @api.model
    def get_sorted_articles(self, search_query="", limit=10, hidden_mode=False):
        """Full-text & title ranked search (R5) returning matches with highlighted body excerpts."""
        query = (search_query or "").strip()
        cutoff = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int(
                "knowledge.fts_search_cut_off",
                DEFAULT_FTS_CUTOFF,
            )
        )
        limit = min(int(limit or 10), cutoff)
        partner_id = self.env.user.partner_id.id

        if hidden_mode:
            # `$` namespace: accessible hidden Workspace articles user is not yet a member of
            member_roots = (
                self.env["knowledge.article.member"]
                .sudo()
                .search([("partner_id", "=", partner_id), ("permission", "!=", "none")])
                .mapped("article_id")
                .ids
            )
            domain = [
                ("active", "=", True),
                ("is_template", "=", False),
                ("is_article_item", "=", False),
                ("category", "=", "workspace"),
                ("is_article_visible_by_everyone", "=", False),
                ("root_article_id", "not in", member_roots),
            ]
            if query:
                domain.append(("name", "ilike", query))
            candidates = self.search(domain, order="favorite_count desc, id desc", limit=limit)
            return [
                {
                    "id": a.id,
                    "name": a.name or _("Untitled"),
                    "display_name": a.display_name,
                    "icon": a.icon or False,
                    "is_user_favorite": bool(a.is_user_favorite),
                    "root_article_name": a.root_article_id.display_name if a.parent_id else "",
                    "headline": "",
                    "category": a.category,
                }
                for a in candidates
            ]

        # Base accessible articles (exclude templates & other users' unrelated private articles)
        own_member_art_ids = (
            self.env["knowledge.article.member"]
            .sudo()
            .search([("partner_id", "=", partner_id), ("permission", "!=", "none")])
            .mapped("article_id")
            .ids
        )
        base_domain = [
            ("active", "=", True),
            ("is_template", "=", False),
            ("is_article_visible", "=", True),
            "|",
            ("category", "!=", "private"),
            ("root_article_id", "in", own_member_art_ids),
        ]

        if not query:
            # Empty query returns current user's favorites first, then recent visible articles
            favs = self.env["knowledge.article.favorite"].search(
                [
                    ("user_id", "=", self.env.uid),
                    ("is_article_active", "=", True),
                    ("article_id.is_template", "=", False),
                ],
                order="sequence asc, id desc",
                limit=limit,
            )
            articles = favs.mapped("article_id").filtered(lambda a: a.user_has_access)
            if not articles:
                articles = self.search(
                    base_domain, order="favorite_count desc, write_date desc", limit=limit
                )
            return [
                {
                    "id": a.id,
                    "name": a.name or _("Untitled"),
                    "display_name": a.display_name,
                    "icon": a.icon or False,
                    "is_user_favorite": bool(a.is_user_favorite),
                    "root_article_name": a.root_article_id.display_name if a.parent_id else "",
                    "headline": "",
                    "category": a.category,
                }
                for a in articles
            ]

        accessible_ids = self.search(base_domain, limit=cutoff * 5).ids
        if not accessible_ids:
            return []

        # Build safe prefix tsquery tokens
        tokens = [t for t in re.findall(r"[\w]+", query) if t]
        tsquery_expr = " & ".join(f"{t}:*" for t in tokens) if tokens else ""
        ilike_pattern = f"%{query}%"

        if tsquery_expr:
            self.env.cr.execute(
                """
                WITH q AS (SELECT to_tsquery('knowledge_config', %(tsq)s) AS tsq)
                SELECT
                    a.id,
                    CASE
                        WHEN COALESCE(a.name, '') ILIKE %(ilike)s
                             AND to_tsvector('knowledge_config', COALESCE(a.body, ''))
                                 @@ q.tsq THEN 1
                        WHEN COALESCE(a.name, '') ILIKE %(ilike)s THEN 2
                        ELSE 3
                    END AS tier,
                    ts_rank(
                        to_tsvector('knowledge_config', COALESCE(a.body, '')), q.tsq
                    ) AS rank_score,
                    CASE WHEN f.id IS NOT NULL THEN 1 ELSE 0 END AS is_fav,
                    CASE
                        WHEN to_tsvector('knowledge_config', COALESCE(a.body, '')) @@ q.tsq THEN
                            ts_headline(
                                'knowledge_config',
                                regexp_replace(COALESCE(a.body, ''), '<[^>]+>', ' ', 'g'),
                                q.tsq,
                                'StartSel=<mark>, StopSel=</mark>, '
                                || 'MaxWords=28, MinWords=8, MaxFragments=1'
                            )
                        ELSE ''
                    END AS headline
                FROM knowledge_article a
                CROSS JOIN q
                LEFT JOIN knowledge_article_favorite f
                    ON f.article_id = a.id AND f.user_id = %(uid)s
                WHERE a.id = ANY(%(ids)s)
                  AND (
                      COALESCE(a.name, '') ILIKE %(ilike)s
                      OR to_tsvector('knowledge_config', COALESCE(a.body, '')) @@ q.tsq
                  )
                ORDER BY tier ASC, rank_score DESC, is_fav DESC, a.id DESC
                LIMIT %(lim)s
                """,
                {
                    "tsq": tsquery_expr,
                    "ilike": ilike_pattern,
                    "uid": self.env.uid,
                    "ids": accessible_ids,
                    "lim": limit,
                },
            )
            rows = self.env.cr.fetchall()
        else:
            self.env.cr.execute(
                """
                SELECT a.id, 2 AS tier, 0.0 AS rank_score,
                       CASE WHEN f.id IS NOT NULL THEN 1 ELSE 0 END AS is_fav, '' AS headline
                FROM knowledge_article a
                LEFT JOIN knowledge_article_favorite f
                    ON f.article_id = a.id AND f.user_id = %(uid)s
                WHERE a.id = ANY(%(ids)s) AND COALESCE(a.name, '') ILIKE %(ilike)s
                ORDER BY is_fav DESC, a.id DESC
                LIMIT %(lim)s
                """,
                {"ilike": ilike_pattern, "uid": self.env.uid, "ids": accessible_ids, "lim": limit},
            )
            rows = self.env.cr.fetchall()

        ordered_ids = [r[0] for r in rows]
        headline_map = {r[0]: (r[4] or "").strip() for r in rows}
        article_map = {a.id: a for a in self.browse(ordered_ids)}

        results = []
        for aid in ordered_ids:
            art = article_map.get(aid)
            if not art:
                continue
            results.append(
                {
                    "id": art.id,
                    "name": art.name or _("Untitled"),
                    "display_name": art.display_name,
                    "icon": art.icon or False,
                    "is_user_favorite": bool(art.is_user_favorite),
                    "root_article_name": art.root_article_id.display_name if art.parent_id else "",
                    "headline": headline_map.get(aid, ""),
                    "category": art.category,
                }
            )
        return results

    # ------------------------------------------------------------------
    # Item Stages & Templates Gallery RPCs
    # ------------------------------------------------------------------

    def create_default_item_stages(self):
        """Ensure a parent article has the three default Item Kanban stages (New, Ongoing, Done)."""
        self.ensure_one()
        if not self.user_can_write:
            raise AccessError(_("You need edit rights to configure stages on this article."))
        Stage = self.env["knowledge.article.stage"]
        existing = Stage.search([("parent_id", "=", self.id)], order="sequence asc, id asc")
        if existing:
            return existing.ids
        stages = Stage.create(
            [
                {"name": _("New"), "sequence": 1, "fold": False, "parent_id": self.id},
                {"name": _("Ongoing"), "sequence": 2, "fold": False, "parent_id": self.id},
                {"name": _("Done"), "sequence": 3, "fold": True, "parent_id": self.id},
            ]
        )
        return stages.ids

    @api.model
    def get_available_templates(self):
        """Return Shared Templates (user gallery articles) and grouped built-in Templates."""
        shared = self.search(
            [
                ("is_template", "=", False),
                ("is_listed_in_templates_gallery", "=", True),
                ("active", "=", True),
            ],
            order="favorite_count desc, name asc",
        )
        shared_list = [
            {
                "id": a.id,
                "name": a.name or _("Untitled"),
                "icon": a.icon or False,
                "description": a.summary or "",
                "cover_image_url": a.cover_image_url or False,
                "body": a.body or "",
                "is_shared_template": True,
                "can_remove": bool(a.user_can_write),
            }
            for a in shared
        ]

        is_admin = self.env.user.has_group("base.group_system")
        categories = self.env["knowledge.article.template.category"].search(
            [], order="sequence asc, id asc"
        )
        builtin_templates = self.sudo().search(
            [
                ("is_template", "=", True),
                ("parent_id", "=", False),
                ("active", "=", True),
            ],
            order="template_category_sequence asc, template_sequence asc, id asc",
        )
        grouped = []
        for cat in categories:
            items = builtin_templates.filtered(lambda t, c=cat: t.template_category_id == c)
            if not items:
                continue
            grouped.append(
                {
                    "id": cat.id,
                    "name": cat.name,
                    "templates": [
                        {
                            "id": t.id,
                            "name": t.template_name or t.name or _("Untitled"),
                            "icon": t.icon or False,
                            "description": t.template_description or "",
                            "cover_image_url": t.cover_image_url or False,
                            "body": t.template_preview or "",
                            "is_shared_template": False,
                            "can_remove": is_admin,
                        }
                        for t in items
                    ],
                }
            )
        return {
            "shared_templates": shared_list,
            "categories": grouped,
        }

    def get_suggested_templates(self):
        """Return unloaded template sub-article annexes for an article created from a template."""
        self.ensure_one()
        if not self.origin_template_id:
            return []
        annexes = self.sudo().search(
            [
                ("parent_id", "=", self.origin_template_id.id),
                ("is_template", "=", True),
                ("is_article_item", "=", False),
                ("template_child_default_create", "=", False),
            ],
            order="template_sequence asc, id asc",
        )
        existing_origins = set(self.sudo().child_ids.mapped("origin_template_id").ids)
        return [
            {
                "id": t.id,
                "name": t.template_name or t.name or _("Untitled"),
                "icon": t.icon or False,
                "description": t.template_description or "",
                "already_loaded": t.id in existing_origins,
            }
            for t in annexes
        ]

    def load_suggested_template(self, template_id):
        """Instantiate an unloaded template annexe as a child article under self."""
        self.ensure_one()
        if not self.user_can_write:
            raise AccessError(_("You need edit rights to add a template annexe here."))
        template = self.sudo().browse(int(template_id)).exists()
        if not template or not template.is_template:
            raise UserError(_("Selected template annexe was not found."))
        child = self._instantiate_template_subtree(
            template, parent_article=self, include_optional=True
        )
        return child.id

    def _instantiate_template_subtree(
        self, template, target_article=None, parent_article=None, include_optional=False
    ):
        """Recursively instantiate articles, stages, and items from a template."""
        is_builtin = bool(template.is_template)
        title = (template.template_name if is_builtin else template.name) or _("Untitled")
        raw_body = (
            template.template_body if is_builtin else template.body
        ) or f"<h1>{Markup.escape(title)}</h1>"

        vals = {
            "name": title,
            "icon": template.icon,
            "cover_image_id": template.cover_image_id.id if template.cover_image_id else False,
            "cover_image_position": template.cover_image_position,
            "full_width": template.full_width,
            "article_properties_definition": template.article_properties_definition,
            "origin_template_id": template.id if is_builtin else False,
            "body": raw_body,
        }

        if target_article:
            target_article.write(vals)
            article = target_article
        else:
            if parent_article:
                vals.update(
                    {
                        "parent_id": parent_article.id,
                        "is_article_item": bool(template.is_article_item),
                        "article_properties": template.article_properties,
                    }
                )
            else:
                vals.update(
                    {
                        "parent_id": False,
                        "internal_permission": "none",
                        "is_article_visible_by_everyone": False,
                        "article_member_ids": [
                            (
                                0,
                                0,
                                {"partner_id": self.env.user.partner_id.id, "permission": "write"},
                            )
                        ],
                    }
                )
            article = self.create(vals)

        id_map = {template.id: article.id}

        # Copy template Kanban stages
        stage_map = {}
        template_stages = (
            self.env["knowledge.article.stage"]
            .sudo()
            .search(
                [("parent_id", "=", template.id)],
                order="sequence asc, id asc",
            )
        )
        for stg in template_stages:
            new_stg = (
                self.env["knowledge.article.stage"]
                .sudo()
                .create(
                    {
                        "name": stg.name,
                        "sequence": stg.sequence,
                        "fold": stg.fold,
                        "parent_id": article.id,
                    }
                )
            )
            stage_map[stg.id] = new_stg.id

        # Instantiate children (items & default sub-articles)
        children = template.sudo().child_ids.filtered(
            lambda c: (
                c.active
                and (include_optional or c.is_article_item or c.template_child_default_create)
            )
        )
        for child_tpl in children.sorted(key=lambda c: (c.template_sequence, c.sequence, c.id)):
            child_art = self._instantiate_template_subtree(
                child_tpl,
                parent_article=article,
                include_optional=include_optional,
            )
            if child_tpl.stage_id and child_tpl.stage_id.id in stage_map:
                child_art.sudo().write({"stage_id": stage_map[child_tpl.stage_id.id]})
            id_map[child_tpl.id] = child_art.id

        # Rewrite embedded view active_id/default_parent_id and links
        if article.body:
            rewritten = _rewrite_embedded_ids(article.body, id_map, parent_id=article.id)
            article.sudo().with_context(knowledge_skip_edition_tracking=True).write(
                {"body": rewritten}
            )

        return article

    @api.model
    def create_article_from_template(self, template_id):
        template = self.sudo().browse(int(template_id)).exists()
        if not template:
            raise UserError(_("Selected template was not found."))
        if not template.is_template and not template.with_user(self.env.user).user_has_access:
            raise AccessError(_("You do not have access to this shared template."))
        article = self._instantiate_template_subtree(template)
        return article.id

    def apply_template(self, template_id):
        self.ensure_one()
        if not self.user_can_write:
            raise AccessError(_("You need edit rights to apply a template to this article."))
        template = self.sudo().browse(int(template_id)).exists()
        if not template:
            raise UserError(_("Selected template was not found."))
        if not template.is_template and not template.with_user(self.env.user).user_has_access:
            raise AccessError(_("You do not have access to this shared template."))
        self._instantiate_template_subtree(template, target_article=self)
        return self.id

    def apply_article_as_template(self, source_article_id):
        return self.apply_template(source_article_id)
