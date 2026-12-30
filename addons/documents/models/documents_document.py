# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import os
import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None


def _build_simple_pdf(title_lines, body_lines, page_count=1):
    """Build a valid multi-line, multi-page PDF without external dependencies."""

    def _pdf_escape(text):
        return (
            text.encode("latin-1", "replace")
            .decode("latin-1")
            .replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )

    objects = []
    # Obj 1: Catalog, Obj 2: Pages, Obj 3: Font Helvetica, Obj 4: Font Helvetica-Bold
    page_obj_nums = []
    next_id = 5
    for pg in range(max(1, page_count)):
        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        page_obj_nums.append((page_id, content_id))

        cmds = ["BT"]
        y = 770
        if pg == 0:
            cmds.append("/F2 18 Tf")
            for tline in title_lines:
                cmds.append(f"56 {y} Td ({_pdf_escape(tline)}) Tj")
                cmds.append(f"-56 {-y} Td")
                y -= 24
            y -= 8
        else:
            cmds.append("/F2 14 Tf")
            cmds.append(f"56 {y} Td ({_pdf_escape(title_lines[0])} - Page {pg + 1}) Tj")
            cmds.append(f"-56 {-y} Td")
            y -= 28

        cmds.append("/F1 10.5 Tf")
        for bline in body_lines:
            if y < 60:
                break
            cmds.append(f"56 {y} Td ({_pdf_escape(bline)}) Tj")
            cmds.append(f"-56 {-y} Td")
            y -= 16
        cmds.append("ET")
        stream = "\n".join(cmds).encode("latin-1", "replace")
        objects.append(
            (
                content_id,
                b"<< /Length "
                + str(len(stream)).encode()
                + b" >>\nstream\n"
                + stream
                + b"\nendstream",
            )
        )
        objects.append(
            (
                page_id,
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                    f"/Contents {content_id} 0 R >>"
                ).encode(),
            )
        )

    kids = " ".join(f"{pid} 0 R" for pid, _ in page_obj_nums)
    header_objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, f"<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_nums)} >>".encode()),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"),
    ]
    all_objs = header_objs + objects

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for oid, body in all_objs:
        offsets[oid] = buf.tell()
        buf.write(f"{oid} 0 obj\n".encode())
        buf.write(body)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    max_id = max(offsets)
    buf.write(f"xref\n0 {max_id + 1}\n".encode())
    buf.write(b"0000000000 65535 f \n")
    for oid in range(1, max_id + 1):
        buf.write(f"{offsets[oid]:010d} 00000 n \n".encode())
    buf.write(
        f"trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return buf.getvalue()


def _render_paper_thumbnail(header_text, subheader, lines, accent=(41, 128, 185)):
    """Render a crisp white paper document preview PNG for Kanban cards."""
    if not Image:
        return False
    width, height = 560, 280
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    font_lg = font_md = font_sm = None
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(path):
            font_lg = ImageFont.truetype(path, 22)
            font_md = ImageFont.truetype(path, 13)
            break
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
    ):
        if os.path.exists(path):
            font_sm = ImageFont.truetype(path, 11)
            break
    font_lg = font_lg or ImageFont.load_default()
    font_md = font_md or ImageFont.load_default()
    font_sm = font_sm or ImageFont.load_default()

    # Subtle header band / logo mark
    draw.rectangle([28, 22, 62, 56], fill=accent)
    draw.rectangle([38, 32, 52, 46], fill=(255, 255, 255))
    draw.text((76, 22), header_text, fill=(28, 34, 42), font=font_lg)
    draw.text((76, 50), subheader, fill=(96, 106, 118), font=font_sm)
    draw.line([(28, 74), (width - 28, 74)], fill=(216, 222, 228), width=2)

    y = 88
    for idx, line in enumerate(lines[:10]):
        is_bold = line.startswith("#")
        txt = line[1:].strip() if is_bold else line
        draw.text(
            (32, y),
            txt[:78],
            fill=(32, 38, 46) if is_bold else (72, 80, 90),
            font=font_md if is_bold else font_sm,
        )
        y += 18 if idx < 8 else 16

    # Subtle bottom rule
    draw.line([(28, height - 22), (width - 28, height - 22)], fill=(230, 234, 238), width=1)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return base64.b64encode(out.getvalue()).decode("ascii")


class CompleteDocumentsDocument(models.Model):
    _name = "documents.document"
    _description = "Document"
    _inherit = ["mail.thread", "mail.activity.mixin", "mail.alias.mixin.optional"]
    _parent_name = "folder_id"
    _parent_store = True
    _order = "sequence asc, id desc"

    # Identity & Type
    name = fields.Char(
        string="Document Name",
        required=True,
        translate=True,
        tracking=True,
        default=lambda self: _("Untitled"),
    )
    active = fields.Boolean(string="Active", default=True, index=True)
    sequence = fields.Integer(string="Display Order", default=100)
    type = fields.Selection(
        [
            ("binary", "File"),
            ("folder", "Folder"),
            ("url", "URL"),
            ("request", "Request"),
        ],
        string="Item Type",
        default="binary",
        required=True,
        index=True,
    )

    # Folder Hierarchy
    folder_id = fields.Many2one(
        "documents.document",
        string="Parent Folder",
        domain=[("type", "=", "folder")],
        ondelete="cascade",
        index=True,
        tracking=True,
    )
    parent_path = fields.Char(string="Hierarchy Path", index=True)
    children_ids = fields.One2many("documents.document", "folder_id", string="Folder Items")
    user_folder_id = fields.Char(string="Virtual Root Key", compute="_calc_user_folder")
    user_root = fields.Selection(
        [
            ("COMPANY", "Company"),
            ("MY", "My Drive"),
            ("SHARED", "Shared with me"),
            ("RECENT", "Recent"),
            ("TRASH", "Trash"),
        ],
        string="Drive Root",
        compute="_calc_user_folder",
    )

    # Binary & Versioning
    attachment_id = fields.Many2one(
        "ir.attachment", string="Primary Attachment", ondelete="cascade", index=True
    )
    previous_attachment_ids = fields.Many2many(
        "ir.attachment",
        "documents_prev_attachment_rel",
        "document_id",
        "attachment_id",
        string="Version History",
    )
    raw = fields.Binary(string="Binary Content", related="attachment_id.raw", readonly=False)
    mimetype = fields.Char(
        string="MIME Type", related="attachment_id.mimetype", store=True, readonly=False
    )
    checksum = fields.Char(string="SHA Checksum", related="attachment_id.checksum", store=True)
    file_size = fields.Integer(
        string="File Size (Bytes)", related="attachment_id.file_size", store=True
    )
    file_extension = fields.Char(
        string="File Extension", compute="_calc_file_extension", store=True
    )
    index_content = fields.Text(
        string="Indexed Text", related="attachment_id.index_content", readonly=False
    )
    is_multipage = fields.Boolean(string="Multi-page PDF", default=False)
    thumbnail = fields.Binary(string="Preview Thumbnail", attachment=True)
    thumbnail_status = fields.Selection(
        [
            ("none", "None"),
            ("present", "Present"),
            ("client_generated", "Client Generated"),
            ("error", "Error"),
        ],
        string="Thumbnail Status",
        default="none",
    )

    # Links & Shortcuts
    url = fields.Char(string="External URL")
    url_preview_image = fields.Char(string="URL Preview Image")
    shortcut_document_id = fields.Many2one(
        "documents.document", string="Shortcut Target", ondelete="cascade"
    )
    shortcut_ids = fields.One2many(
        "documents.document", "shortcut_document_id", string="Inbound Shortcuts"
    )

    # Record Link & Metadata
    res_model = fields.Char(string="Linked Model Name")
    res_id = fields.Many2oneReference(string="Linked Record ID", model_field="res_model")
    res_name = fields.Char(string="Linked Record Title", compute="_calc_res_display")
    res_model_name = fields.Char(string="Linked Model Label", compute="_calc_res_display")
    owner_id = fields.Many2one(
        "res.users",
        string="Owner",
        default=lambda self: self.env.user,
        tracking=True,
        index=True,
    )
    partner_id = fields.Many2one("res.partner", string="Contact", tracking=True, index=True)
    company_id = fields.Many2one("res.company", string="Company", index=True)
    tag_ids = fields.Many2many(
        "documents.tag",
        "documents_document_tag_rel",
        "document_id",
        "tag_id",
        string="Tags",
    )
    favorited_ids = fields.Many2many(
        "res.users",
        "documents_favorite_rel",
        "document_id",
        "user_id",
        string="Starred By",
    )
    is_favorited = fields.Boolean(
        string="Starred", compute="_calc_favorited", inverse="_set_favorited"
    )
    lock_uid = fields.Many2one("res.users", string="Locked By", tracking=True)

    # Upload Request & Folder Email Alias
    request_activity_id = fields.Many2one(
        "mail.activity", string="Upload Request Activity", ondelete="set null"
    )
    requestee_partner_id = fields.Many2one("res.partner", string="Requested Contact")
    alias_tag_ids = fields.Many2many(
        "documents.tag",
        "documents_alias_tag_rel",
        "document_id",
        "tag_id",
        string="Alias Default Tags",
    )
    create_activity_type_id = fields.Many2one(
        "mail.activity.type", string="Auto-Create Activity Type"
    )
    create_activity_user_id = fields.Many2one("res.users", string="Auto-Create Activity Assignee")

    # Sharing, Permissions & Pinned Actions
    document_token = fields.Char(
        string="Internal Token",
        copy=False,
        default=lambda self: secrets.token_urlsafe(24),
        index=True,
    )
    access_token = fields.Char(
        string="Share Access Token", compute="_calc_access_token", store=True, index=True
    )
    access_url = fields.Char(string="Share URL", compute="_calc_access_url")
    access_internal = fields.Selection(
        [("none", "None"), ("view", "Viewer"), ("edit", "Editor")],
        string="Internal Access",
        default="edit",
        required=True,
    )
    access_via_link = fields.Selection(
        [("none", "None"), ("view", "Viewer"), ("edit", "Editor")],
        string="Link Access",
        default="none",
        required=True,
    )
    is_access_via_link_hidden = fields.Boolean(string="Hide From Discoverable Links", default=False)
    access_ids = fields.One2many("documents.access", "document_id", string="Explicit Grants")
    user_permission = fields.Selection(
        [("none", "None"), ("view", "Viewer"), ("edit", "Editor")],
        string="Effective User Permission",
        compute="_calc_user_permission",
    )
    user_can_move = fields.Boolean(string="Can Move Item", compute="_calc_user_permission")
    is_protected = fields.Boolean(
        string="System Protected",
        compute="_compute_is_protected",
        search="_search_is_protected",
    )
    is_company_allowed = fields.Boolean(
        string="Company Allowed",
        compute="_compute_is_company_allowed",
        search="_search_is_company_allowed",
    )
    pinned_action_ids = fields.Many2many(
        "ir.actions.server",
        "documents_pinned_action_rel",
        "folder_id",
        "action_id",
        string="Pinned Folder Actions",
    )
    available_embedded_actions_ids = fields.Many2many(
        "ir.actions.server",
        string="Available Embedded Actions",
        compute="_calc_available_actions",
    )
    trashed_date = fields.Datetime(string="Trashed On", readonly=True)
    last_access_date_group = fields.Selection(
        [
            ("0_today", "Today"),
            ("1_week", "This Week"),
            ("2_month", "This Month"),
            ("3_older", "Older"),
        ],
        string="Recency Bucket",
        compute="_calc_recency_bucket",
    )

    # ------------------------------------------------------------------
    # Computed fields
    # ------------------------------------------------------------------

    @api.depends("document_token")
    def _calc_access_token(self):
        for rec in self:
            rec.access_token = rec.document_token or secrets.token_urlsafe(16)

    @api.depends("access_token")
    def _calc_access_url(self):
        for rec in self:
            base_url = rec.sudo().get_base_url()
            token = rec.access_token or rec.document_token or ""
            rec.access_url = f"{base_url}/odoo/documents/{token}" if token else ""

    def _update_company(self, company_id):
        """Propagate company assignment to records and all child descendants."""
        target_ids = set(self.ids)
        frontier = self
        while frontier:
            children = (
                self.env["documents.document"]
                .with_context(active_test=False)
                .search([("folder_id", "in", frontier.ids), ("id", "not in", list(target_ids))])
            )
            target_ids.update(children.ids)
            frontier = children
        affected = (
            self.env["documents.document"].with_context(active_test=False).browse(list(target_ids))
        )
        affected.with_context(documents_company_syncing=True).write({"company_id": company_id})
        return affected

    @api.depends("name", "attachment_id.name")
    def _calc_file_extension(self):
        self._compute_file_extension()

    def _compute_file_extension(self):
        for rec in self:
            fname = rec.attachment_id.name or rec.name or ""
            if "." in fname and rec.type == "binary":
                rec.file_extension = fname.rsplit(".", 1)[-1].lower()[:12]
            else:
                rec.file_extension = False

    def _compute_thumbnail(self):
        return False

    def _has_versioning(self):
        return True

    def _get_shortcuts_copy_fields(self):
        return [
            "name",
            "type",
            "attachment_id",
            "url",
            "thumbnail",
            "thumbnail_status",
            "partner_id",
            "company_id",
        ]

    def _get_access_update_domain(self):
        return []

    @api.depends("res_model", "res_id")
    def _calc_res_display(self):
        linked = {}
        for rec in self:
            if rec.res_model and rec.res_id and rec.res_model in self.env:
                linked.setdefault(rec.res_model, set()).add(rec.res_id)
        names = {}
        for model_name, res_ids in linked.items():
            model = self.env[model_name]
            records = model.browse(list(res_ids)).exists()
            for target in records:
                names[(model_name, target.id)] = target.display_name
        model_labels = {
            row.model: row.name
            for row in self.env["ir.model"]
            .sudo()
            .search([("model", "in", list(linked))])
        }
        for rec in self:
            if rec.res_model and rec.res_id and rec.res_model in self.env:
                rec.res_name = names.get((rec.res_model, rec.res_id), False)
                rec.res_model_name = model_labels.get(rec.res_model, rec.res_model)
            else:
                rec.res_name = False
                rec.res_model_name = False

    @api.depends("favorited_ids")
    def _calc_favorited(self):
        uid = self.env.uid
        for rec in self:
            rec.is_favorited = uid in rec.favorited_ids.ids

    def _set_favorited(self):
        uid = self.env.uid
        for rec in self:
            if rec.is_favorited:
                rec.favorited_ids = [(4, uid)]
            else:
                rec.favorited_ids = [(3, uid)]

    @api.depends("active", "owner_id", "folder_id", "access_ids")
    def _calc_user_folder(self):
        uid = self.env.uid
        partner_id = self.env.user.partner_id.id
        for rec in self:
            if not rec.active:
                rec.user_root = "TRASH"
                rec.user_folder_id = "TRASH"
            elif rec.folder_id:
                rec.user_folder_id = str(rec.folder_id.id)
                rec.user_root = "MY" if rec.owner_id.id == uid else "COMPANY"
            elif rec.owner_id.id == uid:
                rec.user_root = "MY"
                rec.user_folder_id = "MY"
            elif not rec.owner_id:
                rec.user_root = "COMPANY"
                rec.user_folder_id = "COMPANY"
            elif partner_id in rec.access_ids.mapped("partner_id").ids:
                rec.user_root = "SHARED"
                rec.user_folder_id = "SHARED"
            else:
                rec.user_root = "COMPANY"
                rec.user_folder_id = "COMPANY"

    @api.depends("owner_id", "access_internal", "access_ids.role", "lock_uid")
    def _calc_user_permission(self):
        user = self.env.user
        is_mgr = user.has_group("documents.group_documents_manager") or user.has_group(
            "base.group_system"
        )
        partner = user.partner_id
        for rec in self:
            if is_mgr or rec.owner_id == user:
                perm = "edit"
            else:
                grant = rec.access_ids.filtered(
                    lambda a: (
                        a.partner_id == partner or (a.group_id and user in a.group_id.user_ids)
                    )
                )
                if any(g.role == "edit" for g in grant):
                    perm = "edit"
                elif rec.access_internal == "edit" and not user.share:
                    perm = "edit"
                elif any(g.role == "view" for g in grant) or (
                    rec.access_internal == "view" and not user.share
                ):
                    perm = "view"
                else:
                    perm = "none"
            rec.user_permission = perm
            locked_by_other = bool(rec.lock_uid and rec.lock_uid != user and not is_mgr)
            rec.user_can_move = perm == "edit" and not locked_by_other

    def _get_default_protected_folder_ids(self):
        protected_ids = set()
        for xmlid in (
            "documents.document_inbox_folder",
            "documents.document_products_folder",
            "documents.document_finance_folder",
            "documents.document_legal_folder",
            "documents.document_marketing_folder",
            "documents.document_admin_folder",
        ):
            ref = self.env.ref(xmlid, raise_if_not_found=False)
            if ref:
                protected_ids.add(ref.id)
        return protected_ids

    @api.depends("type")
    def _compute_is_protected(self):
        protected_ids = self._get_default_protected_folder_ids()
        for rec in self:
            rec.is_protected = rec.id in protected_ids

    def _search_is_protected(self, operator, value):
        protected_ids = list(self._get_default_protected_folder_ids())
        want_true = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        return [("id", "in" if want_true else "not in", protected_ids)]

    def _calc_is_protected(self):
        return self._compute_is_protected()

    @api.depends("company_id")
    def _compute_is_company_allowed(self):
        allowed = set(self.env.companies.ids)
        for rec in self:
            rec.is_company_allowed = (not rec.company_id) or (rec.company_id.id in allowed)

    def _search_is_company_allowed(self, operator, value):
        allowed = list(self.env.companies.ids)
        want_true = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        if want_true:
            return ["|", ("company_id", "=", False), ("company_id", "in", allowed)]
        return [("company_id", "!=", False), ("company_id", "not in", allowed)]

    def _get_child_document_default_company(self):
        self.ensure_one()
        return self.company_id or self.env.company

    @api.model
    def _get_unauthorized_root_document_owners_sudo(self):
        return self.env["res.users"].sudo().search([("share", "=", True)])

    def _get_no_unlink_domain(self):
        return [("id", "=", 0)]

    def _get_no_unlink_hierarchy_domain(self):
        protected = self.sudo().with_context(active_test=False).search(
            self._get_no_unlink_domain()
        )
        if not protected:
            return [("id", "=", 0)]
        return [("id", "parent_of", protected.ids)]

    def _raise_if_used_folder(self):
        folder_ids = self.filtered(lambda d: d.type == "folder").ids
        if not folder_ids:
            return
        company_dom = self.env["res.company"].sudo()._get_used_folder_ids_domain(folder_ids)
        if self.env["res.company"].sudo().search_count(company_dom):
            raise UserError(
                _(
                    "One or more selected folders are assigned as active company centralization "
                    "targets and cannot be deleted."
                )
            )
        no_unlink = self.sudo().filtered_domain(self._get_no_unlink_hierarchy_domain())
        if no_unlink:
            names = ", ".join(no_unlink.mapped("name"))
            raise UserError(_("Protected folder(s) cannot be deleted: %s.", names))

    @api.constrains("pinned_action_ids")
    def _check_pinned_action_usage(self):
        for rec in self:
            invalid = rec.sudo().pinned_action_ids.filtered(
                lambda act: act.usage != "documents_embedded"
            )
            if invalid:
                raise ValidationError(
                    _("Only server actions marked for Documents embedding can be pinned.")
                )

    def _embed_action(self, action_id):
        aid = action_id.id if hasattr(action_id, "id") else int(action_id)
        for folder in self.filtered(lambda d: d.type == "folder"):
            if aid not in folder.pinned_action_ids.ids:
                folder.sudo().write({"pinned_action_ids": [(4, aid)]})
        return True

    @api.model
    def _data_embed_if_records_exist(self, folder_xmlids, action_xmlids):
        if isinstance(folder_xmlids, str):
            folder_xmlids = [folder_xmlids]
        if isinstance(action_xmlids, str):
            action_xmlids = [action_xmlids]
        folders = self.env["documents.document"].sudo()
        for fxid in folder_xmlids:
            rec = self.env.ref(fxid, raise_if_not_found=False)
            if rec and rec.type == "folder":
                folders |= rec
        actions = self.env["ir.actions.server"].sudo()
        for axid in action_xmlids:
            act = self.env.ref(axid, raise_if_not_found=False)
            if act:
                actions |= act
        for act in actions:
            folders._embed_action(act.id)
        return True

    @api.model
    def _get_base_server_actions_domain(self):
        return [("usage", "=", "documents_embedded")]

    def _filter_visible_embedded_actions(self, actions):
        if not actions:
            return actions
        base_ids = set(
            self.env["ir.actions.server"].sudo().search(self._get_base_server_actions_domain()).ids
        )
        user = self.env.user
        is_su = self.env.su
        visible = actions.sudo().filtered(
            lambda a: (
                a.id in base_ids
                and (is_su or not a.group_ids or bool(a.group_ids & user.all_group_ids))
            )
        )
        return visible.sorted(key=lambda a: (a.sequence, a.id))

    @api.depends("folder_id.pinned_action_ids", "pinned_action_ids")
    def _calc_available_actions(self):
        for rec in self:
            if rec.type == "folder":
                rec.available_embedded_actions_ids = rec.pinned_action_ids
            elif rec.folder_id:
                rec.available_embedded_actions_ids = rec.folder_id.pinned_action_ids
            else:
                rec.available_embedded_actions_ids = self.env["ir.actions.server"]

    @api.depends("write_date")
    def _calc_recency_bucket(self):
        now = fields.Datetime.now()
        for rec in self:
            stamp = rec.write_date or now
            delta = now - stamp
            if delta < timedelta(days=1):
                rec.last_access_date_group = "0_today"
            elif delta < timedelta(days=7):
                rec.last_access_date_group = "1_week"
            elif delta < timedelta(days=30):
                rec.last_access_date_group = "2_month"
            else:
                rec.last_access_date_group = "3_older"

    # ------------------------------------------------------------------
    # CRUD & Lock Enforcement
    # ------------------------------------------------------------------

    def _alias_get_creation_values(self):
        vals = super()._alias_get_creation_values()
        vals["alias_model_id"] = self.env["ir.model"]._get_id("documents.document")
        if self.id:
            vals["alias_defaults"] = str({"folder_id": self.id})
        return vals

    def _assert_not_locked(self, action_label="modify"):
        user = self.env.user
        is_mgr = user.has_group("documents.group_documents_manager") or user.has_group(
            "base.group_system"
        )
        for rec in self:
            if rec.lock_uid and rec.lock_uid != user and not is_mgr:
                raise AccessError(
                    _("Cannot %s '%s' because it is locked by %s.")
                    % (action_label, rec.name, rec.lock_uid.display_name)
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("document_token"):
                vals["document_token"] = secrets.token_urlsafe(24)
            if vals.get("type") == "binary" and not vals.get("attachment_id") and vals.get("raw"):
                att = self.env["ir.attachment"].create(
                    {
                        "name": vals.get("name") or _("Untitled"),
                        "type": "binary",
                        "raw": vals.pop("raw"),
                        "mimetype": vals.get("mimetype") or "application/octet-stream",
                    }
                )
                vals["attachment_id"] = att.id
        records = super().create(vals_list)
        if not self.env.context.get("documents_skip_audit"):
            for rec in records:
                if rec.type in ("binary", "url", "request"):
                    rec.message_post(
                        body=_(
                            "Document created — Creator: %(creator)s | Original Name: %(fname)s",
                            creator=self.env.user.display_name,
                            fname=rec.name,
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
        return records

    def _copy_with_access_in_allowed_folder(self, default=None):
        """Copy documents, keeping access settings; put copies in My Drive when the
        user has no create right in the source folder."""
        default = dict(default or {})
        user = self.env.user
        is_internal = not user.share and user.has_group("base.group_user")
        if not is_internal:
            raise AccessError(_("Only internal users can duplicate documents."))
        is_manager = user.has_group("documents.group_documents_manager") or user.has_group(
            "base.group_system"
        )
        if default.get("alias_name") and not is_manager:
            raise AccessError(_("Only Documents Administrators can set an alias on a folder."))
        if default.get("owner_id") and default["owner_id"] != user.id:
            raise AccessError(_("You cannot copy a document to another owner."))
        target_folder = default.get("folder_id") or default.get("user_folder_id")
        copies = self.browse()
        for rec in self:
            rec_sudo = rec.sudo()
            vals = dict(default)
            source_folder = rec_sudo.folder_id
            if target_folder:
                folder = self.env["documents.document"].sudo().browse(
                    target_folder.id if hasattr(target_folder, "id") else int(target_folder)
                ).exists()
                if not folder or folder.type != "folder" or folder.user_permission != "edit":
                    raise AccessError(
                        _("You do not have permission to copy documents into this folder.")
                    )
            elif source_folder and source_folder.user_permission != "edit":
                vals["folder_id"] = False
                vals["owner_id"] = user.id
            if "owner_id" not in vals and not target_folder:
                vals["owner_id"] = user.id
            if rec_sudo.attachment_id:
                att_sudo = rec_sudo.attachment_id.sudo()
                att_sudo.check_access("read")
                new_att = att_sudo.with_context(no_document=True).copy(
                    {
                        "name": att_sudo.name,
                        "res_model": rec_sudo.res_model or False,
                        "res_id": rec_sudo.res_id or 0,
                    }
                )
                vals["attachment_id"] = new_att.id
            copies |= super(CompleteDocumentsDocument, rec).copy(vals)
        return copies

    def copy(self, default=None):
        return self._copy_with_access_in_allowed_folder(default=default)

    def write(self, vals):
        if not self:
            return super().write(vals)
        allowed_while_locked = {
            "lock_uid",
            "favorited_ids",
            "is_favorited",
            "thumbnail",
            "thumbnail_status",
        }
        if not set(vals).issubset(allowed_while_locked):
            self._assert_not_locked("modify")
        vals = dict(vals)
        was_active = {rec.id: rec.active for rec in self}
        old_folders = {rec.id: rec.folder_id for rec in self}
        tracking_authors = {
            rec.id: self._get_tracking_author_partner(rec) for rec in self
        }
        if "active" in vals and not vals["active"]:
            if "trashed_date" not in vals:
                vals = dict(vals, trashed_date=fields.Datetime.now())
        elif "active" in vals and vals["active"]:
            vals = dict(vals, trashed_date=False)
        result = super().write(vals)
        if "company_id" in vals and not self.env.context.get("documents_company_syncing"):
            for rec in self:
                rec._update_company(rec.company_id.id)
        if (
            "raw" in vals or "attachment_id" in vals or "type" in vals
        ) and not self.env.context.get("documents_trashing"):
            for rec in self:
                rec_sudo = rec.sudo()
                if rec_sudo.attachment_id:
                    att = rec_sudo.attachment_id.sudo()
                    # Binary-field attachments (res_field set) stay owned by their
                    # source record; relinking them to documents.document would
                    # break the source field (e.g. Nilvera PDF/XML attachments).
                    if not att.res_field and (
                        att.res_model != rec._name or att.res_id != rec.id
                    ):
                        att.with_context(no_document=True).write(
                            {"res_model": rec._name, "res_id": rec.id}
                        )
                    if rec_sudo.res_model and rec_sudo.res_id and rec_sudo.res_model in self.env:
                        target = (
                            self.env[rec_sudo.res_model]
                            .sudo()
                            .browse(rec_sudo.res_id)
                            .exists()
                        )
                        if not target:
                            super(CompleteDocumentsDocument, rec).write(
                                {"res_model": False, "res_id": 0}
                            )
        if "res_model" in vals or "res_id" in vals:
            for rec in self:
                rec_sudo = rec.sudo()
                if target := rec_sudo.res_id:
                    if rec_sudo.res_model in self.env:
                        if not self.env[rec_sudo.res_model].sudo().browse(target).exists():
                            super(CompleteDocumentsDocument, rec).write(
                                {"res_model": False, "res_id": 0}
                            )
        if "active" in vals and vals["active"]:
            for rec in self:
                if not was_active.get(rec.id):
                    rec_sudo = rec.sudo()
                    if rec_sudo.attachment_id:
                        att = rec_sudo.attachment_id.sudo()
                        if not att.res_field and (
                            att.res_model != rec._name or att.res_id != rec.id
                        ):
                            att.with_context(no_document=True).write(
                                {"res_model": rec._name, "res_id": rec.id}
                            )
        if "folder_id" in vals:
            self._post_folder_move_chatter(old_folders, tracking_authors)
        return result

    def _post_folder_move_chatter(self, old_folders, tracking_authors=None):
        """Post per-author moved-in / moved-out chatter messages on the folders."""
        tracking_authors = tracking_authors or {}
        groups_in = {}
        groups_out = {}
        for rec in self:
            old_folder = old_folders.get(rec.id)
            new_folder = rec.folder_id
            author = tracking_authors.get(rec.id) or self.env["res.partner"]
            if old_folder and old_folder != new_folder and old_folder.type == "folder":
                key = (old_folder.id, author.id if author else False)
                entry = groups_out.setdefault(key, [old_folder, author, []])
                entry[2].append(rec)
            if new_folder and new_folder.type == "folder" and old_folder != new_folder:
                key = (new_folder.id, author.id if author else False)
                entry = groups_in.setdefault(key, [new_folder, author, []])
                entry[2].append(rec)
        for label, groups in (("Moved out: %s", groups_out), ("Moved in: %s", groups_in)):
            for folder, author, docs in groups.values():
                names = sorted(rec.sudo().name for rec in docs)
                listing = ", ".join(names)
                folder.sudo().message_post(
                    body=_(label, listing),
                    author_id=author.id if author else False,
                    subtype_xmlid="mail.mt_note",
                )

    def _get_tracking_author_partner(self, rec):
        """Return the partner recorded as tracking author for the document."""
        rec_sudo = rec.sudo()
        tracking = rec_sudo.message_ids.filtered(
            lambda m: m.message_type == "tracking"
            and any(tv.field_id.name == "folder_id" for tv in m.tracking_value_ids)
        ).sorted(lambda m: m.id, reverse=True)
        if not tracking:
            return self.env["res.partner"]
        author = tracking[:1].author_id
        if not author:
            return self.env["res.partner"]
        if author == self.env.user.partner_id:
            return self.env.user.partner_id
        return author

    def unlink(self):
        self._assert_not_locked("delete")
        if not self.env.context.get("_force_unlink_documents"):
            self._raise_if_used_folder()
        return super(
            CompleteDocumentsDocument, self.with_context(documents_unlinking_doc=True)
        ).unlink()

    # ------------------------------------------------------------------
    # Core Document Business Actions
    # ------------------------------------------------------------------

    def toggle_favorited(self):
        uid = self.env.uid
        for rec in self:
            if uid in rec.favorited_ids.ids:
                rec.favorited_ids = [(3, uid)]
            else:
                rec.favorited_ids = [(4, uid)]
        return True

    def toggle_lock(self):
        user = self.env.user
        is_mgr = user.has_group("documents.group_documents_manager") or user.has_group(
            "base.group_system"
        )
        for rec in self:
            if not rec.lock_uid:
                rec.lock_uid = user
            elif rec.lock_uid == user or is_mgr:
                rec.lock_uid = False
            else:
                raise AccessError(
                    _("Only %s or a Documents Administrator can unlock '%s'.")
                    % (rec.lock_uid.display_name, rec.name)
                )
        return True

    def action_archive(self):
        self._assert_not_locked("trash")
        folder_ids = self.filtered(lambda d: d.folder_id).mapped("folder_id").ids
        result = self.write({"active": False, "trashed_date": fields.Datetime.now()})
        if folder_ids:
            self._post_trash_chatter(folder_ids)
        return result

    def _post_trash_chatter(self, folder_ids):
        """Post one chatter message per folder listing the documents sent to the trash."""
        by_folder = {}
        for rec in self.sudo():
            if rec.folder_id and rec.folder_id.id in folder_ids:
                bucket = by_folder.setdefault(rec.folder_id.id, self.env["documents.document"])
                by_folder[rec.folder_id.id] = bucket | rec
        for folder_id, docs in by_folder.items():
            folder = self.env["documents.document"].sudo().browse(folder_id)
            listing = ", ".join(sorted(docs.mapped("name")))
            folder.message_post(
                body=_("Moved to the trash: %s", listing),
                subtype_xmlid="mail.mt_note",
            )

    def action_unarchive(self):
        return self.with_context(active_test=False).write({"active": True, "trashed_date": False})

    def replace_attachment(self, filename, raw_bytes, mimetype=None):
        """Replace binary file content while archiving the previous version into history."""
        self.ensure_one()
        self._assert_not_locked("replace")
        if self.attachment_id:
            self.previous_attachment_ids = [(4, self.attachment_id.id)]
        att = self.env["ir.attachment"].create(
            {
                "name": filename or self.name,
                "type": "binary",
                "raw": raw_bytes,
                "mimetype": mimetype or "application/octet-stream",
            }
        )
        vals = {
            "attachment_id": att.id,
            "type": "binary",
            "name": filename or self.name,
        }
        was_request = self.type == "request"
        requestee = self.requestee_partner_id or self.partner_id
        if self.request_activity_id:
            self.request_activity_id.action_feedback(feedback=_("Requested document uploaded."))
            vals["request_activity_id"] = False
        self.write(vals)
        self.message_post(
            body=_("Uploaded new version: %s", filename or self.name),
            subtype_xmlid="mail.mt_note",
        )
        if was_request and requestee:
            requester = self.owner_id.partner_id if self.owner_id else self.env.user.partner_id
            if requester and requester != self.env.user.partner_id:
                self.message_post(
                    body=_(
                        "%(requester)s: the requested document '%(name)s' was uploaded by "
                        "%(uploader)s.",
                        requester=requester.display_name,
                        name=filename or self.name,
                        uploader=self.env.user.display_name,
                    ),
                    author_id=False,
                    partner_ids=[requester.id],
                    subtype_xmlid="mail.mt_note",
                )
        return att

    def action_delete_from_history(self, attachment_id):
        self.ensure_one()
        self._assert_not_locked("modify version history of")
        att = self.previous_attachment_ids.filtered(lambda a: a.id == attachment_id)
        if att:
            self.previous_attachment_ids = [(3, att.id)]
            att.unlink()
        return True

    def action_restore_from_history(self, attachment_id):
        self.ensure_one()
        self._assert_not_locked("restore version of")
        old = self.previous_attachment_ids.filtered(lambda a: a.id == attachment_id)
        if not old:
            raise UserError(_("Selected version was not found in history."))
        if self.attachment_id:
            self.previous_attachment_ids = [(4, self.attachment_id.id)]
        self.previous_attachment_ids = [(3, old.id)]
        self.write({"attachment_id": old.id, "name": old.name})
        return True

    def check_acl_diff(self, target_folder_id):
        """Return True if moving records to target_folder_id alters internal or link ACLs."""
        target = self.browse(target_folder_id).exists()
        if not target or target.type != "folder":
            return False
        for rec in self:
            if (
                rec.access_internal != target.access_internal
                or rec.access_via_link != target.access_via_link
            ):
                return True
        return False

    def action_move_folder(self, target_folder_id, force=False):
        self._assert_not_locked("move")
        target = self.browse(target_folder_id).exists()
        if not target or target.type != "folder":
            raise UserError(_("Please choose a valid destination folder."))
        for rec in self:
            if rec.id == target.id:
                raise UserError(_("A folder cannot be moved into itself."))
        if not force and self.check_acl_diff(target.id):
            return {
                "needs_confirmation": True,
                "target_folder_id": target.id,
                "target_folder_name": target.name,
                "target_access_internal": target.access_internal,
                "target_access_via_link": target.access_via_link,
                "message": _(
                    "Moving to '%(folder)s' updates access permissions "
                    "(Internal: %(internal)s, Link: %(link)s).",
                    folder=target.name,
                    internal=target.access_internal,
                    link=target.access_via_link,
                ),
            }
        self.write(
            {
                "folder_id": target.id,
                "access_internal": target.access_internal,
                "access_via_link": target.access_via_link,
            }
        )
        return {"needs_confirmation": False, "moved_ids": self.ids}

    def action_create_shortcut(self, target_folder_id=False):
        created = self.env["documents.document"]
        copy_fields = self._get_shortcuts_copy_fields()
        for rec in self:
            target = rec.shortcut_document_id or rec
            folder = target_folder_id or rec.folder_id.id
            vals = {
                "folder_id": folder,
                "shortcut_document_id": target.id,
                "owner_id": self.env.uid,
                "tag_ids": [(6, 0, target.tag_ids.ids)],
            }
            for fname in copy_fields:
                if fname == "name":
                    vals["name"] = rec.name
                elif fname in self._fields:
                    fval = target[fname]
                    vals[fname] = fval.id if hasattr(fval, "id") else fval
            created |= self.create(vals)
        return created

    def action_change_owner(self, new_owner_id):
        self._assert_not_locked("change owner of")
        return self.write({"owner_id": new_owner_id})

    def action_update_access_rights(
        self,
        access_internal=None,
        access_via_link=None,
        is_access_via_link_hidden=None,
        partners=None,
        groups=None,
    ):
        self._assert_not_locked("update sharing permissions on")
        vals = {}
        summary_parts = []
        if access_internal is not None:
            vals["access_internal"] = access_internal
            summary_parts.append(f"Internal={access_internal}")
        if access_via_link is not None:
            vals["access_via_link"] = access_via_link
            summary_parts.append(f"Link={access_via_link}")
        if is_access_via_link_hidden is not None:
            vals["is_access_via_link_hidden"] = bool(is_access_via_link_hidden)
        if vals:
            self.write(vals)
            folders = self.filtered(lambda d: d.type == "folder")
            if folders:
                desc_domain = [
                    ("id", "child_of", folders.ids),
                    ("id", "not in", self.ids),
                ] + self._get_access_update_domain()
                descendants = self.with_context(active_test=False).search(desc_domain)
                if descendants:
                    descendants.write(vals)

        access_model = self.env["documents.access"]
        for rec in self:
            for pid, role_spec in (partners or {}).items():
                pid_int = int(pid)
                existing = rec.access_ids.filtered(lambda a, p=pid_int: a.partner_id.id == p)
                if role_spec in (False, None, "none"):
                    existing.unlink()
                    summary_parts.append(f"Removed partner {pid_int}")
                else:
                    role = role_spec[0] if isinstance(role_spec, (list, tuple)) else role_spec
                    exp = (
                        role_spec[1]
                        if isinstance(role_spec, (list, tuple)) and len(role_spec) > 1
                        else False
                    )
                    if existing:
                        existing.write({"role": role, "expiration_date": exp})
                    else:
                        access_model.create(
                            {
                                "document_id": rec.id,
                                "partner_id": pid_int,
                                "role": role,
                                "expiration_date": exp,
                            }
                        )
                    summary_parts.append(f"Partner {pid_int}={role}")

            for gid, role_spec in (groups or {}).items():
                gid_int = int(gid)
                existing = rec.access_ids.filtered(lambda a, g=gid_int: a.group_id.id == g)
                if role_spec in (False, None, "none"):
                    existing.unlink()
                    summary_parts.append(f"Removed group {gid_int}")
                else:
                    role = role_spec[0] if isinstance(role_spec, (list, tuple)) else role_spec
                    if existing:
                        existing.write({"role": role})
                    else:
                        access_model.create(
                            {"document_id": rec.id, "group_id": gid_int, "role": role}
                        )
                    summary_parts.append(f"Group {gid_int}={role}")

        if summary_parts:
            self.env["documents.access.tracking"].sudo().create(
                {
                    "changes": ", ".join(summary_parts),
                    "documents": ",".join(str(i) for i in self.ids),
                    "user_id": self.env.uid,
                }
            )
        return True

    def action_folder_embed_action(self, server_action_id):
        self.ensure_one()
        if self.type != "folder":
            raise UserError(_("Server actions can only be pinned to folders."))
        action = self.env["ir.actions.server"].browse(server_action_id).exists()
        if not action:
            raise UserError(_("Selected server action was not found."))
        if action in self.pinned_action_ids:
            self.pinned_action_ids = [(3, action.id)]
        else:
            self.pinned_action_ids = [(4, action.id)]
        return True

    def action_execute_embedded_action(self, server_action_id):
        action = self.env["ir.actions.server"].browse(server_action_id).exists()
        if not action:
            raise UserError(_("Embedded action not found."))
        return action.with_context(
            active_model="documents.document",
            active_id=self[:1].id,
            active_ids=self.ids,
        ).run()

    def get_documents_actions(self, folder_id=False):
        """Return pinned Server Actions available for the given folder."""
        folder = self.browse(folder_id).exists() if folder_id else self[:1].folder_id
        actions = folder.pinned_action_ids if folder else self.env["ir.actions.server"]
        actions = self._filter_visible_embedded_actions(actions)
        return [{"id": act.id, "name": act.name} for act in actions]

    def action_link_to_record(self, res_model=False, res_id=False):
        self._assert_not_locked("link")
        if res_model and res_model not in self.env:
            raise UserError(_("Model %s does not exist.", res_model))
        if res_model and not res_id:
            model_rec = self.env["ir.model"].sudo().search([("model", "=", res_model)], limit=1)
            return {
                "type": "ir.actions.act_window",
                "name": _("Link to a record"),
                "res_model": "documents.link_to_record_wizard",
                "view_mode": "form",
                "views": [(False, "form")],
                "target": "new",
                "context": {
                    "default_document_ids": [(6, 0, self.ids)],
                    "default_model_id": model_rec.id if model_rec else False,
                    "lock_link_model": True,
                },
            }
        self.write({"res_model": res_model or False, "res_id": res_id or 0})
        return True

    def _pdf_split(self, new_files=None):
        """Split a PDF document into new document records per page selection."""
        self.ensure_one()
        self._assert_not_locked("split")
        if not self.attachment_id:
            raise UserError(_("No PDF attachment found to split."))
        split_atts = self.attachment_id._pdf_split(new_files=new_files)
        created = self.env["documents.document"]
        owner_id = self.owner_id.id if self.owner_id else False
        for att in split_atts:
            created |= self.create(
                {
                    "name": att.name,
                    "type": "binary",
                    "attachment_id": att.id,
                    "folder_id": self.folder_id.id,
                    "partner_id": self.partner_id.id,
                    "company_id": self.company_id.id,
                    "tag_ids": [(6, 0, self.tag_ids.ids)],
                }
            )
        if owner_id:
            created.sudo().write({"owner_id": owner_id})
        return created

    @api.model
    def _from_access_token(self, access_token, skip_log=False):
        return (
            self.sudo()
            .with_context(active_test=False)
            .search([("access_token", "=", access_token)], limit=1)
        )

    @api.model
    def _get_gc_clear_bin_domain(self):
        delay_days = max(
            1,
            self.env["ir.config_parameter"].sudo().get_int("documents.deletion_delay", 30) or 30,
        )
        cutoff = fields.Datetime.now() - timedelta(days=delay_days)
        return [
            ("active", "=", False),
            ("trashed_date", "!=", False),
            ("trashed_date", "<", cutoff),
            ("id", "not in", self._get_no_unlink_hierarchy_domain_ids()),
        ]

    @api.model
    def _get_no_unlink_hierarchy_domain_ids(self):
        protected = self.sudo().with_context(active_test=False).search(
            self._get_no_unlink_domain()
        )
        if not protected:
            return []
        return self.sudo().with_context(active_test=False).search(
            [("id", "parent_of", protected.ids)]
        ).ids

    @api.model
    def _gc_clear_bin(self):
        expired = (
            self.sudo().with_context(active_test=False).search(self._get_gc_clear_bin_domain())
        )
        count = len(expired)
        expired.unlink()
        return count

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """Ingest inbound folder-alias email attachments as documents."""
        defaults = dict(custom_values or {})
        folder = (
            self.browse(defaults.get("folder_id")).exists()
            if defaults.get("folder_id")
            else self.env.ref("documents.document_inbox_folder", raise_if_not_found=False)
        )
        subject = msg_dict.get("subject") or _("Incoming Email Document")
        defaults.setdefault("name", subject)
        defaults.setdefault("type", "binary")
        if folder:
            defaults["folder_id"] = folder.id
            if folder.alias_tag_ids and "tag_ids" not in defaults:
                defaults["tag_ids"] = [(6, 0, folder.alias_tag_ids.ids)]
        doc = super().message_new(msg_dict, custom_values=defaults)
        if folder and folder.create_activity_type_id:
            doc.activity_schedule(
                activity_type_id=folder.create_activity_type_id.id,
                user_id=folder.create_activity_user_id.id or self.env.uid,
                summary=subject,
            )
        return doc

    @api.model
    def get_details_panel_res_models(self):
        candidates = ["res.partner", "sale.order", "account.move", "stock.picking"]
        models_out = []
        ir_model = self.env["ir.model"].sudo()
        for mname in candidates:
            if mname in self.env:
                rec = ir_model.search([("model", "=", mname)], limit=1)
                if rec:
                    models_out.append({"model": mname, "name": rec.name})
        return models_out

    @api.model
    def search_panel_select_range(self, field_name, **kwargs):
        """Provide virtual Drive roots plus Company/My Drive folder hierarchy."""
        if field_name != "folder_id":
            return super().search_panel_select_range(field_name, **kwargs)
        folders = self.search(
            [("type", "=", "folder"), ("active", "=", True)], order="sequence, name"
        )
        values = [
            {"id": "ALL", "display_name": _("All"), "parent_id": False, "kind": "root"},
            {"id": "COMPANY", "display_name": _("Company"), "parent_id": False, "kind": "root"},
            {"id": "MY", "display_name": _("My Drive"), "parent_id": False, "kind": "root"},
            {
                "id": "SHARED",
                "display_name": _("Shared with me"),
                "parent_id": False,
                "kind": "root",
            },
            {"id": "RECENT", "display_name": _("Recent"), "parent_id": False, "kind": "root"},
            {"id": "TRASH", "display_name": _("Trash"), "parent_id": False, "kind": "root"},
        ]
        for folder in folders:
            parent_key = (
                folder.folder_id.id
                if folder.folder_id
                else ("MY" if folder.owner_id.id == self.env.uid else "COMPANY")
            )
            values.append(
                {
                    "id": folder.id,
                    "display_name": folder.name,
                    "parent_id": parent_key,
                    "kind": "folder",
                    "access_token": folder.access_token,
                }
            )
        return {"parent_field": "folder_id", "values": values}

    # ------------------------------------------------------------------
    # Unified Owl 3 Workspace Batch Payload RPC
    # ------------------------------------------------------------------

    @api.model
    def _serialize_document_card(self, rec):
        size_bytes = rec.file_size or 0
        if size_bytes >= 1024 * 1024:
            size_label = f"{size_bytes / (1024 * 1024):.1f}MB"
        elif size_bytes >= 1024:
            size_label = f"{round(size_bytes / 1024)}kB"
        elif size_bytes > 0:
            size_label = f"{size_bytes}B"
        else:
            size_label = ""

        next_act = rec.activity_ids[:1]
        return {
            "id": rec.id,
            "name": rec.name,
            "type": rec.type,
            "active": rec.active,
            "folder_id": rec.folder_id.id or False,
            "folder_name": rec.folder_id.name or "",
            "owner_id": rec.owner_id.id or False,
            "owner_name": rec.owner_id.name if rec.owner_id else "",
            "partner_id": rec.partner_id.id or False,
            "partner_name": rec.partner_id.name if rec.partner_id else "",
            "company_id": rec.company_id.id or False,
            "company_name": rec.company_id.name if rec.company_id else "",
            "mimetype": rec.mimetype or "",
            "has_embedded_pdf": bool(getattr(rec, "has_embedded_pdf", False)),
            "file_size": size_bytes,
            "size_label": size_label,
            "file_extension": rec.file_extension or "",
            "is_multipage": rec.is_multipage,
            "has_thumbnail": bool(rec.thumbnail),
            "has_versioning": bool(rec._has_versioning()),
            "access_token": rec.access_token,
            "access_url": rec.access_url,
            "access_internal": rec.access_internal,
            "access_via_link": rec.access_via_link,
            "is_access_via_link_hidden": rec.is_access_via_link_hidden,
            "user_permission": rec.user_permission,
            "user_can_move": rec.user_can_move,
            "is_protected": rec.is_protected,
            "is_favorited": rec.is_favorited,
            "lock_uid": rec.lock_uid.id or False,
            "lock_user_name": rec.lock_uid.name if rec.lock_uid else "",
            "shortcut_document_id": rec.shortcut_document_id.id or False,
            "url": rec.url or "",
            "res_model": rec.res_model or "",
            "res_id": rec.res_id or 0,
            "res_name": rec.res_name or "",
            "res_model_name": rec.res_model_name or "",
            "write_date": fields.Datetime.to_string(rec.write_date) if rec.write_date else "",
            "write_date_label": rec.write_date.strftime("%b %d, %I:%M %p").lstrip("0")
            if rec.write_date
            else "",
            "tags": [{"id": t.id, "name": t.name, "color": t.color or 1} for t in rec.tag_ids],
            "pinned_actions": [
                {"id": a.id, "name": a.name}
                for a in rec._filter_visible_embedded_actions(rec.available_embedded_actions_ids)
            ],
            "activity_state": rec.activity_state or False,
            "activity_summary": next_act.summary if next_act else "",
            "has_upload_activity": bool(
                rec.type == "request" or (next_act and next_act.activity_category == "upload_file")
            ),
            "versions": [
                {
                    "id": a.id,
                    "name": a.name,
                    "create_date": fields.Datetime.to_string(a.create_date)
                    if a.create_date
                    else "",
                    "file_size": a.file_size or 0,
                }
                for a in rec.previous_attachment_ids
            ],
            "access_grants": [
                {
                    "id": g.id,
                    "partner_id": g.partner_id.id or False,
                    "partner_name": g.partner_id.name if g.partner_id else "",
                    "partner_email": g.partner_id.email if g.partner_id else "",
                    "group_id": g.group_id.id or False,
                    "group_name": g.group_id.name if g.group_id else "",
                    "role": g.role,
                    "expiration_date": fields.Datetime.to_string(g.expiration_date)
                    if g.expiration_date
                    else "",
                }
                for g in rec.access_ids
            ],
        }

    @api.model
    def _get_workspace_search_fields(self):
        """Return ordered searchable field labels derived from the active search view."""
        items = [
            {"name": "name", "label": _("Name")},
            {"name": "tag_ids", "label": _("Tags")},
            {"name": "owner_id", "label": _("Owner")},
            {"name": "partner_id", "label": _("Contact")},
            {"name": "index_content", "label": _("Indexed Content")},
            {"name": "create_uid", "label": _("Created by")},
            {"name": "type", "label": _("Type")},
        ]
        known = {row["name"] for row in items}
        try:
            from lxml import etree

            arch_info = self.get_view(view_type="search")
            root = etree.fromstring(arch_info["arch"].encode("utf-8"))
            for node in root.findall(".//field"):
                fname = node.get("name")
                if fname and fname not in known and fname in self._fields:
                    label = node.get("string") or self._fields[fname].string or fname
                    items.append({"name": fname, "label": label})
                    known.add(fname)
        except Exception:
            pass
        return items

    @api.model
    def _apply_workspace_filters(self, domain, quick_filter=None, spreadsheets_only=False):
        return domain

    @api.model
    def get_workspace_data(
        self,
        folder_key="COMPANY",
        search_query="",
        tag_ids=None,
        token=None,
        search_field=None,
        no_shortcuts=False,
        quick_filter=None,
        spreadsheets_only=False,
    ):
        """Return complete 3-pane Documents workspace state in a single RPC."""
        uid = self.env.uid
        partner_id = self.env.user.partner_id.id

        # Optional deep-link token resolution
        focus_doc_id = False
        if token:
            target = self.with_context(active_test=False).search(
                [("access_token", "=", token)], limit=1
            )
            if target:
                if target.type == "folder":
                    folder_key = target.id
                else:
                    focus_doc_id = target.id
                    folder_key = target.folder_id.id if target.folder_id else "COMPANY"

        # Default to Company -> Inbox if default COMPANY requested and Inbox exists
        all_folders = self.search(
            [("type", "=", "folder"), ("active", "=", True)], order="sequence asc, name asc"
        )
        folder_tree = []
        for f in all_folders:
            root_bucket = "MY" if (not f.folder_id and f.owner_id.id == uid) else "COMPANY"
            folder_tree.append(
                {
                    "id": f.id,
                    "name": f.name,
                    "parent_id": f.folder_id.id or False,
                    "root": root_bucket,
                    "access_token": f.access_token,
                    "is_protected": f.is_protected,
                    "has_children": bool(f.children_ids.filtered(lambda c: c.type == "folder")),
                }
            )

        active_folder = False
        breadcrumbs = []
        domain = []
        ctx = dict(self.env.context)

        if folder_key == "TRASH":
            ctx["active_test"] = False
            domain = [("active", "=", False)]
            breadcrumbs = [{"key": "TRASH", "name": _("Trash")}]
        elif folder_key == "ALL":
            domain = [("active", "=", True)]
            breadcrumbs = [{"key": "ALL", "name": _("All")}]
        elif folder_key == "MY":
            domain = [("active", "=", True), ("owner_id", "=", uid), ("folder_id", "=", False)]
            breadcrumbs = [{"key": "MY", "name": _("My Drive")}]
        elif folder_key == "SHARED":
            domain = [
                ("active", "=", True),
                ("access_ids.partner_id", "=", partner_id),
            ]
            breadcrumbs = [{"key": "SHARED", "name": _("Shared with me")}]
        elif folder_key == "RECENT":
            domain = [("active", "=", True), ("type", "!=", "folder")]
            breadcrumbs = [{"key": "RECENT", "name": _("Recent")}]
        elif folder_key == "COMPANY":
            domain = [("active", "=", True), ("folder_id", "=", False), ("owner_id", "=", False)]
            breadcrumbs = [{"key": "COMPANY", "name": _("Company")}]
        else:
            try:
                fid = int(folder_key)
            except (TypeError, ValueError):
                fid = 0
            folder_rec = self.browse(fid).exists()
            if folder_rec and folder_rec.type == "folder":
                active_folder = self._serialize_document_card(folder_rec)
                domain = [("active", "=", True), ("folder_id", "=", folder_rec.id)]
                chain = []
                cur = folder_rec
                while cur:
                    chain.insert(0, {"key": cur.id, "name": cur.name})
                    cur = cur.folder_id
                root_key = "MY" if folder_rec.owner_id.id == uid else "COMPANY"
                root_label = _("My Drive") if root_key == "MY" else _("Company")
                breadcrumbs = [{"key": root_key, "name": root_label}] + chain
            else:
                folder_key = "COMPANY"
                domain = [
                    ("active", "=", True),
                    ("folder_id", "=", False),
                    ("owner_id", "=", False),
                ]
                breadcrumbs = [{"key": "COMPANY", "name": _("Company")}]

        if search_query:
            target_field = (
                search_field if (search_field and search_field in self._fields) else "name"
            )
            domain.append((target_field, "ilike", search_query))
        if no_shortcuts:
            domain.append(("shortcut_document_id", "=", False))
        if tag_ids:
            domain.append(("tag_ids", "in", tag_ids))
        domain = self._apply_workspace_filters(
            domain, quick_filter=quick_filter, spreadsheets_only=spreadsheets_only
        )

        records = self.with_context(**ctx).search(
            domain, order="type desc, sequence asc, id desc", limit=200
        )
        subfolders = [self._serialize_document_card(r) for r in records if r.type == "folder"]
        files = [self._serialize_document_card(r) for r in records if r.type != "folder"]

        tags = self.env["documents.tag"].search([], order="sequence asc, name asc")
        partners = self.env["res.partner"].search([], order="name asc", limit=60)
        users = self.env["res.users"].search([("share", "=", False)], order="name asc", limit=40)
        groups = self.env["res.group.functional"].search([], order="name asc", limit=40)
        companies = self.env["res.company"].search([], order="name asc")
        pinned = active_folder["pinned_actions"] if active_folder else []
        all_embed_actions = self._filter_visible_embedded_actions(
            self.env["ir.actions.server"]
            .sudo()
            .search(self._get_base_server_actions_domain(), order="sequence asc, name asc")
        )

        return {
            "folder_key": folder_key,
            "active_folder": active_folder,
            "breadcrumbs": breadcrumbs,
            "folder_tree": folder_tree,
            "subfolders": subfolders,
            "files": files,
            "total_count": len(subfolders) + len(files),
            "focus_doc_id": focus_doc_id,
            "pinned_actions": pinned,
            "all_embedded_actions": [{"id": a.id, "name": a.name} for a in all_embed_actions],
            "search_fields": self._get_workspace_search_fields(),
            "tags": [{"id": t.id, "name": t.name, "color": t.color or 1} for t in tags],
            "partners": [{"id": p.id, "name": p.name, "email": p.email or ""} for p in partners],
            "users": [{"id": u.id, "name": u.name} for u in users],
            "groups": [{"id": g.id, "name": g.name} for g in groups],
            "companies": [{"id": c.id, "name": c.name} for c in companies],
            "linkable_models": self.get_details_panel_res_models(),
            "is_internal_user": bool(
                not self.env.user.share and self.env.user.has_group("base.group_user")
            ),
            "spreadsheet_enabled": bool("handler" in self._fields),
        }

    # ------------------------------------------------------------------
    # Clean-Room Demo Seeder (authentic crisp PDFs + paper thumbnails)
    # ------------------------------------------------------------------

    @api.model
    def _seed_documents_demo(self):
        inbox = self.env.ref("documents.document_inbox_folder", raise_if_not_found=False)
        if not inbox:
            return True
        if self.search_count([("folder_id", "=", inbox.id)]) >= 4:
            return True

        tag_model = self.env["documents.tag"]
        tag_map = {}
        for name, color in (
            ("2026", 1),
            ("Purchases", 4),
            ("Legal", 2),
            ("Contracts", 9),
        ):
            existing = tag_model.search([("name", "=", name)], limit=1)
            tag_map[name] = existing or tag_model.create({"name": name, "color": color})

        partner_model = self.env["res.partner"]
        harbor = partner_model.search(
            [("name", "=", "Harbor Furniture")], limit=1
        ) or partner_model.create(
            {"name": "Harbor Furniture", "email": "billing@harbor-furn.example"}
        )
        acme = partner_model.search(
            [("name", "=", "Acme Corporation")], limit=1
        ) or partner_model.create({"name": "Acme Corporation", "email": "legal@acme-corp.example"})
        lumber = partner_model.search(
            [("name", "=", "Lumber Supply Co.")], limit=1
        ) or partner_model.create(
            {"name": "Lumber Supply Co.", "email": "ar@lumber-supply.example"}
        )

        admin_user = self.env.ref("base.user_admin", raise_if_not_found=False) or self.env.user
        upload_act_type = self.env.ref("documents.mail_documents_data_md", raise_if_not_found=False)

        # 1. Requested Document placeholder card (top-left in Inbox)
        req_doc = self.with_context(documents_skip_audit=True).create(
            {
                "name": "Signed Q4 Insurance Certificate",
                "type": "request",
                "sequence": 10,
                "folder_id": inbox.id,
                "owner_id": admin_user.id,
                "requestee_partner_id": acme.id,
                "partner_id": acme.id,
                "tag_ids": [(6, 0, [tag_map["Legal"].id, tag_map["Contracts"].id])],
            }
        )
        if upload_act_type:
            act = req_doc.activity_schedule(
                activity_type_id=upload_act_type.id,
                user_id=admin_user.id,
                summary="Upload Signed Q4 Insurance Certificate",
                date_deadline=fields.Date.today() + timedelta(days=14),
            )
            req_doc.request_activity_id = act.id

        # Helper to seed realistic PDFs + crisp paper thumbnails
        specs = [
            {
                "seq": 20,
                "name": "lumber_supply_invoice.pdf",
                "partner": lumber,
                "tags": ["2026", "Purchases"],
                "fav": False,
                "multipage": False,
                "accent": (110, 72, 42),
                "header": "INVOICE",
                "sub": "Lumber Supply Co.  |  Invoice #LS-2026-0417  |  Date: Nov 28, 2026",
                "lines": [
                    "#Bill To: YourCompany Operations - San Francisco Warehouse",
                    "Account Ref: PO-2026-00912     Payment Terms: Net 30 Days",
                    "---------------------------------------------------------------------",
                    "#Description                                    Qty      Unit    Total",
                    "Kiln-Dried White Oak Panels (2400x1200)          14     $84.00  $1,176.00",
                    "Baltic Birch Structural Plywood (18mm)           20     $46.50    $930.00",
                    "Freight & Palletized Dock Delivery                1    $145.00    $145.00",
                    "---------------------------------------------------------------------",
                    "#Subtotal: $2,251.00    |    Tax (8.5%): $191.34    |    Due: $2,442.34",
                ],
            },
            {
                "seq": 30,
                "name": "Acme_Insurance_Policy.pdf",
                "partner": acme,
                "tags": ["Legal", "2026", "Contracts"],
                "fav": False,
                "multipage": True,
                "accent": (46, 86, 128),
                "header": "INSURANCE CONTRACT",
                "sub": "Commercial General Liability Policy  |  Policy #ACM-88410-2026",
                "lines": [
                    "#1. Parties",
                    "This Commercial Insurance Policy is issued between YourCompany Inc.",
                    "and Acme Insurance Underwriters for the 2026-2027 coverage period.",
                    "#2. Coverage Scope & Limits",
                    "Aggregate general liability protection up to $2,000,000 per occurrence,",
                    "including warehouse inventory, transit liability, and premises coverage.",
                    "#3. Renewal & Claims Notice",
                    "Annual renewal notices are issued 45 calendar days prior to expiration.",
                    "Claims support desk: claims@acme-corp.example  |  24/7 Incident Line",
                ],
            },
            {
                "seq": 40,
                "name": "Commercial-Lease-Agreement.pdf",
                "partner": acme,
                "tags": ["Legal", "Contracts"],
                "fav": False,
                "multipage": True,
                "accent": (64, 96, 84),
                "header": "COMMERCIAL LEASE AGREEMENT",
                "sub": "Parties to the Agreement  |  Suite 400 Warehouse & Studio",
                "lines": [
                    "#Landlord: Acme Property Holdings LLC     Tenant: YourCompany Inc.",
                    "Premises: 420 Harbor Industrial Blvd, Suite 400, San Francisco, CA",
                    "#Term for which the property is leased",
                    "Commencement Date: January 1, 2026     Expiration: December 31, 2028",
                    "Base Monthly Rent: $6,450.00 due on the first business day each month.",
                    "#Maintenance & Operating Covenants",
                    "Tenant maintains interior fixtures and commercial liability coverage.",
                    "Landlord maintains structural roof, HVAC plant, and exterior access.",
                    "#Parking: Up to 14 designated commercial stalls assigned to Suite 400.",
                ],
            },
            {
                "seq": 50,
                "name": "harbor_invoice_2026.pdf",
                "partner": harbor,
                "tags": ["2026", "Purchases"],
                "fav": True,
                "multipage": False,
                "accent": (32, 138, 168),
                "header": "INVOICE",
                "sub": "Harbor Furniture Studio  |  Invoice No: HF-2026-007  |  Nov 2026",
                "lines": [
                    "#From: Harbor Furniture Studio, 210 Pier Way, San Francisco, CA",
                    "To: YourCompany Procurement  |  Reference: PO-2026-02881",
                    "---------------------------------------------------------------------",
                    "#Description                                              Amount",
                    "[HF-C13] Aluminum Conference Chair  x 2                 $ 157.60",
                    "[HF-D18] Acoustic Corner Desk (Left Sit)                $ 385.00",
                    "---------------------------------------------------------------------",
                    "Subtotal: $ 542.60    |    Tax (10%): $ 54.26",
                    "#Total Due: $ 596.86   (Payment Terms: 21 days invoice date)",
                ],
            },
        ]

        for item in specs:
            pdf_bytes = _build_simple_pdf(
                [item["header"], item["sub"]],
                [line.lstrip("#") for line in item["lines"]],
                page_count=2 if item["multipage"] else 1,
            )
            thumb_b64 = _render_paper_thumbnail(
                item["header"], item["sub"], item["lines"], accent=item["accent"]
            )
            att = self.env["ir.attachment"].create(
                {
                    "name": item["name"],
                    "type": "binary",
                    "raw": pdf_bytes,
                    "mimetype": "application/pdf",
                }
            )
            doc = self.with_context(documents_skip_audit=True, tracking_disable=True).create(
                {
                    "name": item["name"],
                    "type": "binary",
                    "sequence": item["seq"],
                    "folder_id": inbox.id,
                    "owner_id": False,
                    "partner_id": item["partner"].id,
                    "attachment_id": att.id,
                    "is_multipage": item["multipage"],
                    "thumbnail": thumb_b64,
                    "thumbnail_status": "present" if thumb_b64 else "none",
                    "tag_ids": [(6, 0, [tag_map[t].id for t in item["tags"]])],
                    "favorited_ids": [(4, admin_user.id)] if item["fav"] else [],
                }
            )
            doc.message_post(
                body=_(
                    "Document created — Original Name: %s | Source: User created",
                    item["name"],
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True
