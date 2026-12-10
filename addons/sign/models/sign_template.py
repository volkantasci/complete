# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import random
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .sign_pdf_utils import (
    as_raw_bytes,
    build_cert_seal_overlay_pdf,
    build_hash_overlay_pdf,
    build_items_overlay_pdf,
    count_pdf_pages,
    generate_sample_contract_pdf,
    lock_pdf_acroform,
    merge_overlay_incremental,
)


class SignTemplateTag(models.Model):
    _name = "sign.template.tag"
    _description = "Signature Template Tag"
    _order = "name asc, id asc"

    _unique_name = models.Constraint(
        "UNIQUE(name)",
        "Tag names must be unique.",
    )

    name = fields.Char(string="Tag Name", required=True, translate=True)
    color = fields.Integer(
        string="Color Index",
        default=lambda self: random.randint(1, 11),
    )


class SignTemplate(models.Model):
    _name = "sign.template"
    _description = "Signature Template"
    _order = "id desc"

    _signature_request_validity_check = models.Constraint(
        "CHECK(signature_request_validity > 0)",
        "Default validity period must be greater than zero days.",
    )

    name = fields.Char(string="Name", required=True, default="New Template", copy=True)
    document_ids = fields.One2many(
        "sign.document",
        "template_id",
        string="Documents",
        copy=True,
    )
    sign_item_ids = fields.One2many(
        "sign.item",
        "template_id",
        string="Signature Items",
        domain=[("page", ">", -1)],
    )
    sign_item_role_ids = fields.One2many(
        "sign.item.role",
        compute="_compute_sign_item_role_ids",
        inverse="_inverse_sign_item_role_ids",
        string="Roles",
    )
    responsible_count = fields.Integer(
        string="Responsible Count",
        compute="_compute_sign_item_role_ids",
    )
    active = fields.Boolean(default=True)
    favorited_ids = fields.Many2many(
        "res.users",
        "sign_template_favorited_users_rel",
        "template_id",
        "user_id",
        string="Favorited Users",
        default=lambda self: self.env.user,
    )
    is_favorite = fields.Boolean(
        string="Favorite",
        compute="_compute_is_favorite",
        inverse="_inverse_is_favorite",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Owner",
        default=lambda self: self.env.user,
        ondelete="set null",
    )
    sign_request_ids = fields.One2many(
        "sign.request",
        "template_id",
        string="Signature Requests",
    )
    tag_ids = fields.Many2many("sign.template.tag", string="Tags")
    color = fields.Integer(string="Color")
    redirect_url = fields.Char(string="Redirect Link", default="")
    redirect_url_text = fields.Char(string="Link Label", translate=True, default="Close")
    signed_count = fields.Integer(string="Signed", compute="_compute_request_counts")
    in_progress_count = fields.Integer(string="In Progress", compute="_compute_request_counts")
    signature_request_validity = fields.Integer(string="Valid for", default=60, required=True)
    authorized_ids = fields.Many2many(
        "res.users",
        "sign_template_authorized_users_rel",
        "template_id",
        "user_id",
        string="Authorized Users",
        default=lambda self: self.env.user,
    )
    group_ids = fields.Many2many("res.groups", string="Authorized Groups")
    cc_partner_ids = fields.Many2many(
        "res.partner",
        "sign_template_cc_rel",
        "template_id",
        "partner_id",
        string="CC",
    )
    has_sign_requests = fields.Boolean(
        string="Has Sign Requests",
        compute="_compute_has_sign_requests",
        compute_sudo=True,
        store=True,
    )
    is_sharing = fields.Boolean(string="Shared", compute="_compute_is_sharing")
    is_one_time_request = fields.Boolean(string="One-Time Request", default=False)
    model_id = fields.Many2one(
        "ir.model",
        string="Available in",
        index="btree_not_null",
        domain=[("model", "!=", "sign.request"), ("is_mail_thread", "=", True)],
        ondelete="set null",
    )
    model_name = fields.Char(related="model_id.model", string="Model Name", readonly=True)
    message = fields.Html(string="Message")
    create_month_year = fields.Char(
        string="Created Month",
        compute="_compute_create_month_year",
    )

    @api.depends("create_date")
    def _compute_create_month_year(self):
        for rec in self:
            dt = (
                fields.Datetime.context_timestamp(rec, rec.create_date) if rec.create_date else None
            )
            rec.create_month_year = dt.strftime("%b %Y") if dt else ""

    @api.depends("document_ids.sign_item_ids.responsible_id")
    def _compute_sign_item_role_ids(self):
        for rec in self:
            roles = rec.document_ids.mapped("sign_item_ids.responsible_id")
            rec.sign_item_role_ids = roles
            rec.responsible_count = len(roles)

    def _inverse_sign_item_role_ids(self):
        # Role list edits happen directly on sign.item.role records via the inline notebook table
        return

    @api.depends("favorited_ids")
    def _compute_is_favorite(self):
        uid = self.env.uid
        for rec in self:
            rec.is_favorite = uid in rec.favorited_ids.ids

    def _inverse_is_favorite(self):
        for rec in self:
            if rec.is_favorite:
                rec.favorited_ids = [(4, self.env.uid)]
            else:
                rec.favorited_ids = [(3, self.env.uid)]

    @api.depends("sign_request_ids", "sign_request_ids.active")
    def _compute_has_sign_requests(self):
        for rec in self:
            count = (
                self.env["sign.request"]
                .sudo()
                .with_context(active_test=False)
                .search_count([("template_id", "=", rec.id)])
            )
            rec.has_sign_requests = count > 0

    @api.depends("sign_request_ids.state", "sign_request_ids.active")
    def _compute_request_counts(self):
        for rec in self:
            reqs = rec.sign_request_ids.filtered("active")
            rec.in_progress_count = len(reqs.filtered(lambda r: r.state == "sent"))
            rec.signed_count = len(reqs.filtered(lambda r: r.state == "signed"))

    def _compute_is_sharing(self):
        uid = self.env.uid
        for rec in self:
            rec.is_sharing = bool(
                self.env["sign.request"]
                .sudo()
                .search_count(
                    [
                        ("template_id", "=", rec.id),
                        ("state", "=", "shared"),
                        ("create_uid", "=", uid),
                    ]
                )
            )

    @api.constrains("model_id", "sign_item_ids")
    def _constraint_model_items(self):
        for rec in self:
            if not rec.model_id:
                continue
            for item in rec.sign_item_ids:
                item_model = item.type_id.model_id
                if item_model and item_model.model != "res.partner" and item_model != rec.model_id:
                    raise ValidationError(
                        _(
                            "Template target model '%s' conflicts with field '%s' linked to '%s'.",
                            rec.model_id.name,
                            item.type_id.name,
                            item_model.name,
                        )
                    )

    def write(self, vals):
        is_mgr = self.env.user.has_group("sign.group_sign_manager")
        if any(k in vals for k in ("user_id", "authorized_ids", "group_ids")) and not is_mgr:
            for rec in self:
                if rec.user_id and rec.user_id != self.env.user:
                    raise UserError(
                        _("Only the template owner or a Sign Administrator may update access.")
                    )
        res = super().write(vals)
        if "authorized_ids" in vals:
            for rec in self.sudo():
                custom_types = rec.sign_item_ids.mapped("type_id").filtered("custom")
                for ctype in custom_types:
                    ctype.authorized_users |= rec.authorized_ids
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_existing_signature(self):
        for rec in self:
            if rec.has_sign_requests:
                raise UserError(
                    _(
                        "Template '%s' cannot be deleted because signature requests reference it. "
                        "Archive it instead.",
                        rec.name,
                    )
                )

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        dom = list(domain or [])
        if name:
            dom = [("name", operator, name)] + dom
        recs = self.search(dom, limit=limit)
        uid = self.env.uid
        ordered = sorted(recs, key=lambda r: (0 if uid in r.favorited_ids.ids else 1, -r.id))
        return [(r.id, r.display_name) for r in ordered]

    @api.model
    def create_from_attachment_data(self, attachment_data_list, active=True, name=None):
        """Create a multi-PDF template from uploaded base64 files (R1)."""
        if not attachment_data_list:
            raise ValidationError(_("Upload at least one PDF document."))
        first_name = name or attachment_data_list[0].get("name") or "New Template"
        tpl = self.create(
            {
                "name": first_name,
                "active": active,
                "is_one_time_request": not active,
            }
        )
        for idx, data in enumerate(attachment_data_list):
            self.env["sign.document"].create_from_attachment_data(data, tpl.id, sequence=idx)
        return {"id": tpl.id, "name": tpl.name}

    @api.model
    def create_sign_template_from_ir_attachment_data(
        self, attachment_id, res_model=False, res_id=False
    ):
        """Convert an existing Chatter PDF attachment into a one-time template."""
        att = self.env["ir.attachment"].browse(int(attachment_id)).exists()
        att_bytes = as_raw_bytes(att.raw) if att else b""
        if not att_bytes:
            raise UserError(_("Selected attachment is missing or empty."))
        b64 = base64.b64encode(att_bytes).decode("ascii")
        model_rec = (
            self.env["ir.model"].sudo().search([("model", "=", res_model)], limit=1)
            if res_model and res_model != "sign.request"
            else False
        )
        tpl = self.create(
            {
                "name": att.name or "Document.pdf",
                "active": False,
                "is_one_time_request": True,
                "model_id": model_rec.id if model_rec else False,
            }
        )
        self.env["sign.document"].create_from_attachment_data(
            {"name": att.name or "Document.pdf", "datas": b64},
            tpl.id,
            sequence=0,
        )
        return {
            "id": tpl.id,
            "name": tpl.name,
            "reference_doc": f"{res_model},{int(res_id)}" if res_model and res_id else False,
        }

    def update_from_attachment_data(self, attachment_data_list):
        """Append additional PDF documents to an existing editable template."""
        self.ensure_one()
        if self.has_sign_requests:
            raise UserError(_("Cannot add documents to a template with existing requests."))
        next_seq = max(self.document_ids.mapped("sequence") or [-1]) + 1
        created_ids = []
        for offset, data in enumerate(attachment_data_list or []):
            doc = self.env["sign.document"].create_from_attachment_data(
                data, self.id, sequence=next_seq + offset
            )
            created_ids.append(doc.id)
        return created_ids

    def update_document(self, document_id, attachment_data):
        """Replace a document by duplicating the template and preserving placed items (R1)."""
        self.ensure_one()
        old_doc = self.env["sign.document"].browse(int(document_id)).exists()
        if not old_doc or old_doc.template_id != self:
            raise UserError(_("Document does not belong to this template."))
        new_tpl = self.copy({"name": f"{self.name} (Updated)", "is_one_time_request": False})
        target_seq = old_doc.sequence
        target_new_doc = new_tpl.document_ids.filtered(lambda d: d.sequence == target_seq)[:1]
        raw_bytes = base64.b64decode(attachment_data.get("datas") or "")
        locked = lock_pdf_acroform(raw_bytes)
        new_att = self.env["ir.attachment"].create(
            {
                "name": attachment_data.get("name") or old_doc.name or "Document.pdf",
                "raw": locked,
                "mimetype": "application/pdf",
                "res_model": "sign.document",
                "res_id": target_new_doc.id if target_new_doc else 0,
            }
        )
        if target_new_doc:
            target_new_doc.write({"attachment_id": new_att.id})
        return new_tpl.go_to_custom_template()

    def go_to_custom_template(self, sign_directly_without_mail=False):
        self.ensure_one()
        return {
            "name": self.name,
            "type": "ir.actions.client",
            "tag": "sign.Template",
            "context": {
                "id": self.id,
                "sign_directly_without_mail": sign_directly_without_mail,
            },
        }

    def toggle_favorited(self):
        for rec in self:
            if self.env.uid in rec.favorited_ids.ids:
                rec.favorited_ids = [(3, self.env.uid)]
            else:
                rec.favorited_ids = [(4, self.env.uid)]
        return True

    def open_sign_send_dialog(self, sign_directly=False, reference_doc=False):
        self.ensure_one()
        ctx = dict(
            self.env.context,
            active_id=self.id,
            default_template_id=self.id,
            sign_directly_without_mail=bool(
                sign_directly or self.env.context.get("sign_directly_without_mail")
            ),
        )
        if reference_doc:
            ctx["default_reference_doc"] = reference_doc
        return {
            "name": _("New Signature Request"),
            "type": "ir.actions.act_window",
            "res_model": "sign.send.request",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
            "context": ctx,
        }

    def open_shared_sign_request(self):
        self.ensure_one()
        if not self.active:
            raise UserError(_("Archived templates cannot be shared via public link."))
        if self.responsible_count > 1:
            raise UserError(
                _(
                    "Templates with multiple signer roles cannot be shared via a single public "
                    "link. Use Send instead."
                )
            )
        req = self.env["sign.request"].search(
            [
                ("template_id", "=", self.id),
                ("state", "=", "shared"),
                ("create_uid", "=", self.env.uid),
            ],
            limit=1,
        )
        if not req:
            role = (
                self.sign_item_role_ids[:1]
                or self.env.ref("sign.sign_item_role_default", raise_if_not_found=False)
                or self.env["sign.item.role"].search([], limit=1)
            )
            req = self.env["sign.request"].create(
                {
                    "template_id": self.id,
                    "reference": self.name,
                    "state": "shared",
                    "send_channel": "shared",
                    "template_tags": [(6, 0, self.tag_ids.ids)],
                    "request_item_ids": [(0, 0, {"role_id": role.id})],
                }
            )
        wiz = self.env["sign.request.share"].create(
            {"template_id": self.id, "sign_request_id": req.id}
        )
        return {
            "name": _("Share Document"),
            "type": "ir.actions.act_window",
            "res_model": "sign.request.share",
            "res_id": wiz.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
        }

    def stop_sharing(self):
        for rec in self:
            shared = self.env["sign.request"].search(
                [
                    ("template_id", "=", rec.id),
                    ("state", "=", "shared"),
                    ("create_uid", "=", self.env.uid),
                ]
            )
            shared.unlink()
        return True

    def action_duplicate(self):
        self.ensure_one()
        dup = self.copy({"name": f"{self.name} (Copy)", "is_one_time_request": False})
        return dup.go_to_custom_template()

    def action_template_configuration(self):
        self.ensure_one()
        return {
            "name": self.name,
            "type": "ir.actions.act_window",
            "res_model": "sign.template",
            "res_id": self.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }

    def action_template_preview(self):
        self.ensure_one()
        doc = self.document_ids[:1]
        doc_bytes = as_raw_bytes(doc.attachment_id.raw) if doc else b""
        if not doc_bytes:
            raise UserError(_("Add a PDF document before previewing this template."))
        sample_entries = []
        for item in doc.sign_item_ids.filtered(lambda i: i.page > 0):
            itype = item.type_id.item_type
            val = item.name or item.type_id.placeholder or item.type_id.name
            if itype == "checkbox":
                val = "on"
            elif itype in ("signature", "initial"):
                val = ""
            sample_entries.append(
                {
                    "page": item.page,
                    "posX": item.posX,
                    "posY": item.posY,
                    "width": item.width,
                    "height": item.height,
                    "alignment": item.alignment,
                    "item_type": itype,
                    "value": val,
                }
            )
        overlay, regions = build_items_overlay_pdf(doc_bytes, sample_entries)
        merged = merge_overlay_incremental(doc_bytes, overlay, regions, title="Template Preview")
        wiz = self.env["sign.template.preview"].create(
            {
                "template_id": self.id,
                "document_id": doc.id,
                "pdf_data": base64.b64encode(merged).decode("ascii"),
            }
        )
        return {
            "name": _("Template Preview"),
            "type": "ir.actions.act_window",
            "res_model": "sign.template.preview",
            "res_id": wiz.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
        }

    def open_requests(self):
        self.ensure_one()
        return {
            "name": _("Signature Requests"),
            "type": "ir.actions.act_window",
            "res_model": "sign.request",
            "view_mode": "list,kanban,form",
            "views": [[False, "list"], [False, "kanban"], [False, "form"]],
            "domain": [("template_id", "=", self.id)],
        }

    def get_action_in_progress_requests(self):
        self.ensure_one()
        return {
            "name": _("In Progress Requests"),
            "type": "ir.actions.act_window",
            "res_model": "sign.request",
            "view_mode": "list,kanban,form",
            "views": [[False, "list"], [False, "kanban"], [False, "form"]],
            "domain": [("template_id", "=", self.id), ("state", "=", "sent")],
        }

    def get_action_signed_requests(self):
        self.ensure_one()
        return {
            "name": _("Signed Requests"),
            "type": "ir.actions.act_window",
            "res_model": "sign.request",
            "view_mode": "list,kanban,form",
            "views": [[False, "list"], [False, "kanban"], [False, "form"]],
            "domain": [("template_id", "=", self.id), ("state", "=", "signed")],
        }

    def create_item_and_role(self, role_name=None):
        """Create a new signer role and attach a hidden placeholder item (page=-1) to bind it."""
        self.ensure_one()
        if self.has_sign_requests:
            raise UserError(_("Cannot add roles to a locked template."))
        doc = self.document_ids[:1]
        if not doc:
            raise UserError(_("Upload a PDF document before adding roles."))
        existing_count = len(self.sign_item_role_ids)
        role = self.env["sign.item.role"].create(
            {
                "name": role_name or _("Signer %s", existing_count + 1),
                "sequence": (existing_count + 1) * 10,
            }
        )
        text_type = self.env.ref("sign.sign_item_type_text", raise_if_not_found=False) or (
            self.env["sign.item.type"].search([], limit=1)
        )
        self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": text_type.id,
                "responsible_id": role.id,
                "page": -1,
                "posX": 0.0,
                "posY": 0.0,
                "width": 0.01,
                "height": 0.01,
                "name": "",
            }
        )
        return {
            "id": role.id,
            "name": role.name,
            "sequence": role.sequence,
            "assign_to": False,
            "auth_method": False,
            "change_authorized": False,
        }

    def get_template_items_roles_info(self):
        """Return full template editor state payload for ``sign.Template`` client action."""
        self.ensure_one()
        docs = self.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        all_items = docs.mapped("sign_item_ids")
        active_items = all_items.filtered(lambda i: i.page > 0)
        roles = all_items.mapped("responsible_id").sorted(key=lambda r: (r.sequence, r.id))
        if not roles:
            default_role = self.env.ref(
                "sign.sign_item_role_default", raise_if_not_found=False
            ) or self.env["sign.item.role"].search([], limit=1)
            if default_role:
                roles = default_role

        role_color_map = {role.id: idx % 12 for idx, role in enumerate(roles)}
        role_payload = []
        for role in roles:
            rcount = len(active_items.filtered(lambda i, rid=role.id: i.responsible_id.id == rid))
            role_payload.append(
                {
                    "id": role.id,
                    "name": role.name,
                    "sequence": role.sequence,
                    "default": role.default,
                    "color_idx": role_color_map[role.id],
                    "item_count": rcount,
                    "assign_to": [role.assign_to.id, role.assign_to.display_name]
                    if role.assign_to
                    else False,
                    "auth_method": role.auth_method or False,
                    "change_authorized": role.change_authorized,
                }
            )

        doc_payload = []
        for doc in docs:
            doc_items = []
            for item in doc.sign_item_ids.filtered(lambda i: i.page > 0):
                doc_items.append(
                    {
                        "id": item.id,
                        "document_id": doc.id,
                        "type_id": item.type_id.id,
                        "item_type": item.type_id.item_type,
                        "type_name": item.type_id.name,
                        "icon": item.type_id.icon or "text_fields",
                        "tip": item.type_id.tip or "Fill in",
                        "responsible_id": item.responsible_id.id,
                        "color_idx": role_color_map.get(item.responsible_id.id, 0),
                        "required": item.required,
                        "constant": item.constant,
                        "name": item.name or item.type_id.placeholder or item.type_id.name,
                        "page": item.page,
                        "posX": item.posX,
                        "posY": item.posY,
                        "width": item.width,
                        "height": item.height,
                        "alignment": item.alignment or "left",
                        "option_ids": [o.value for o in item.option_ids],
                        "radio_set_id": item.radio_set_id.id if item.radio_set_id else False,
                        "num_options": item.num_options,
                        "transaction_id": item.transaction_id,
                    }
                )
            doc_payload.append(
                {
                    "id": doc.id,
                    "name": doc.name or "Document.pdf",
                    "sequence": doc.sequence,
                    "num_pages": doc.num_pages,
                    "attachment_id": doc.attachment_id.id,
                    "pdf_url": f"/web/content/{doc.attachment_id.id}?download=false",
                    "items": doc_items,
                }
            )

        item_types = self.env["sign.item.type"].get_sidebar_item_types(self.id)
        return {
            "id": self.id,
            "name": self.name,
            "active": self.active,
            "is_one_time_request": self.is_one_time_request,
            "has_sign_requests": self.has_sign_requests,
            "signed_count": self.signed_count,
            "is_sharing": self.is_sharing,
            "responsible_count": len(roles),
            "manage_template_access": self.env.user.has_group("sign.manage_template_access"),
            "is_manager": self.env.user.has_group("sign.group_sign_manager"),
            "tag_ids": [{"id": t.id, "name": t.name, "color": t.color} for t in self.tag_ids],
            "all_tags": [
                {"id": t.id, "name": t.name, "color": t.color}
                for t in self.env["sign.template.tag"].search([])
            ],
            "documents": doc_payload,
            "roles": role_payload,
            "item_types": item_types,
        }

    def get_radio_set_info_by_item_id(self, item_id):
        item = self.env["sign.item"].browse(int(item_id)).exists()
        if not item or not item.radio_set_id:
            return {"radio_set_id": False, "num_options": 0, "item_ids": []}
        return {
            "radio_set_id": item.radio_set_id.id,
            "num_options": item.radio_set_id.num_options,
            "item_ids": item.radio_set_id.radio_items.ids,
        }

    def update_from_pdfviewer(self, sign_items=None, deleted_sign_item_ids=None, name=None):
        """Persist item additions, updates, radio-set sizing, and deletions from the PDF editor."""
        self.ensure_one()
        if name and name != self.name:
            self.write({"name": name})
        if self.has_sign_requests:
            raise UserError(
                _("This template has linked signature requests and its fields are read-only.")
            )
        item_model = self.env["sign.item"]
        option_model = self.env["sign.item.option"]

        if deleted_sign_item_ids:
            to_del = item_model.browse([int(x) for x in deleted_sign_item_ids if int(x) > 0])
            to_del.exists().filtered(lambda i: i.template_id == self).unlink()

        id_map = {}
        for key, payload in (sign_items or {}).items():
            raw_id = int(payload.get("id") or key)
            vals = {}
            for fld in (
                "document_id",
                "type_id",
                "responsible_id",
                "required",
                "constant",
                "name",
                "page",
                "posX",
                "posY",
                "width",
                "height",
                "alignment",
                "transaction_id",
            ):
                if fld in payload and payload[fld] is not None:
                    vals[fld] = payload[fld]
            if "options" in payload:
                opt_ids = option_model.get_selection_ids_from_value(payload["options"])
                vals["option_ids"] = [(6, 0, opt_ids)]

            if raw_id > 0:
                rec = item_model.browse(raw_id).exists()
                if rec and rec.template_id == self:
                    rec.write(vals)
                    id_map[str(key)] = rec.id
                    if "num_options" in payload and rec.type_id.item_type == "radio":
                        self._sync_radio_set_count(rec, int(payload["num_options"]))
            else:
                if not vals.get("document_id"):
                    vals["document_id"] = self.document_ids[:1].id
                if not vals.get("transaction_id"):
                    vals["transaction_id"] = abs(raw_id)
                rec = item_model.create(vals)
                id_map[str(key)] = rec.id
                if rec.type_id.item_type == "radio":
                    desired = max(2, int(payload.get("num_options") or 2))
                    self._sync_radio_set_count(rec, desired)
        return id_map

    def _sync_radio_set_count(self, anchor_item, desired_count):
        desired_count = max(2, min(12, desired_count))
        rset = anchor_item.radio_set_id
        if not rset:
            rset = self.env["sign.item.radio.set"].create({})
            anchor_item.write({"radio_set_id": rset.id})
        existing = rset.radio_items.sorted(key=lambda r: r.id)
        if len(existing) < desired_count:
            for offset in range(len(existing), desired_count):
                self.env["sign.item"].create(
                    {
                        "document_id": anchor_item.document_id.id,
                        "type_id": anchor_item.type_id.id,
                        "responsible_id": anchor_item.responsible_id.id,
                        "radio_set_id": rset.id,
                        "required": anchor_item.required,
                        "name": anchor_item.name,
                        "page": anchor_item.page,
                        "posX": min(0.95, anchor_item.posX + offset * 0.032),
                        "posY": anchor_item.posY,
                        "width": anchor_item.width,
                        "height": anchor_item.height,
                        "alignment": anchor_item.alignment,
                    }
                )
        elif len(existing) > desired_count:
            excess = existing[desired_count:]
            excess.unlink()

    @api.model
    def trigger_template_tour(self):
        """Create and open an interactive sample PDF template (empty-state action)."""
        pdf_bytes = generate_sample_contract_pdf("Sample Service Agreement")
        b64 = base64.b64encode(pdf_bytes).decode("ascii")
        res = self.create_from_attachment_data(
            [{"name": "Sample Service Agreement.pdf", "datas": b64}],
            active=True,
            name="Sample Service Agreement.pdf",
        )
        tpl = self.browse(res["id"])
        doc = tpl.document_ids[:1]
        role = self.env.ref("sign.sign_item_role_default", raise_if_not_found=False)
        name_type = self.env.ref("sign.sign_item_type_name", raise_if_not_found=False)
        date_type = self.env.ref("sign.sign_item_type_date", raise_if_not_found=False)
        sig_type = self.env.ref("sign.sign_item_type_signature", raise_if_not_found=False)
        if doc and role and name_type and date_type and sig_type:
            self.env["sign.item"].create(
                [
                    {
                        "document_id": doc.id,
                        "type_id": name_type.id,
                        "responsible_id": role.id,
                        "page": 1,
                        "posX": 0.290,
                        "posY": 0.345,
                        "width": 0.280,
                        "height": 0.025,
                        "name": "Name",
                    },
                    {
                        "document_id": doc.id,
                        "type_id": date_type.id,
                        "responsible_id": role.id,
                        "page": 1,
                        "posX": 0.705,
                        "posY": 0.345,
                        "width": 0.160,
                        "height": 0.025,
                        "name": "Date",
                    },
                    {
                        "document_id": doc.id,
                        "type_id": sig_type.id,
                        "responsible_id": role.id,
                        "page": 1,
                        "posX": 0.105,
                        "posY": 0.470,
                        "width": 0.340,
                        "height": 0.072,
                        "name": "Signature",
                    },
                ]
            )
        return tpl.go_to_custom_template()

    @api.autovacuum
    def _gc_sign_items(self):
        cutoff = fields.Datetime.now() - timedelta(hours=24)
        stale_dummies = (
            self.env["sign.item"].sudo().search([("page", "<", 0), ("create_date", "<", cutoff)])
        )
        candidate_roles = stale_dummies.mapped("responsible_id").filtered(
            lambda r: not r.default and not r.ir_actions_server_id
        )
        stale_dummies.with_context(skip_lock_check=True).unlink()
        for role in candidate_roles:
            if not self.env["sign.item"].sudo().search_count([("responsible_id", "=", role.id)]):
                if (
                    not self.env["sign.request.item"]
                    .sudo()
                    .search_count([("role_id", "=", role.id)])
                ):
                    role.unlink()
        orphan_sets = (
            self.env["sign.item.radio.set"]
            .sudo()
            .search([])
            .filtered(lambda rs: not rs.radio_items)
        )
        orphan_sets.unlink()
        used_opt_ids = set(self.env["sign.item"].sudo().search([]).mapped("option_ids").ids)
        unused_opts = (
            self.env["sign.item.option"].sudo().search([("id", "not in", list(used_opt_ids))])
        )
        unused_opts.unlink()


class SignDocument(models.Model):
    _name = "sign.document"
    _description = "Signature Template Document"
    _order = "sequence asc, id asc"
    _prevent_merge = True
    _disable_data_merge = True

    sequence = fields.Integer(default=0)
    attachment_id = fields.Many2one(
        "ir.attachment",
        string="Attachment",
        required=True,
        index=True,
        ondelete="restrict",
    )
    raw = fields.Binary(related="attachment_id.raw", readonly=False)
    name = fields.Char(related="attachment_id.name", readonly=False)
    template_id = fields.Many2one(
        "sign.template",
        string="Template",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sign_item_ids = fields.One2many(
        "sign.item",
        "document_id",
        string="Signature Items",
        copy=True,
    )
    num_pages = fields.Integer(
        string="Number of Pages",
        compute="_compute_num_pages",
        store=True,
    )

    @api.depends("attachment_id.raw")
    def _compute_num_pages(self):
        for rec in self:
            rec.num_pages = count_pdf_pages(as_raw_bytes(rec.attachment_id.raw))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            att_id = vals.get("attachment_id")
            if att_id:
                att = self.env["ir.attachment"].sudo().browse(att_id)
                if att.res_model and att.res_model != "sign.document":
                    dup = att.copy({"res_model": "sign.document", "res_id": 0})
                    vals["attachment_id"] = dup.id
        docs = super().create(vals_list)
        for doc in docs:
            if doc.attachment_id and not doc.attachment_id.res_id:
                doc.attachment_id.sudo().write({"res_model": "sign.document", "res_id": doc.id})
        return docs

    @api.model
    def create_from_attachment_data(self, attachment_data, template_id, sequence=0):
        raw_b64 = attachment_data.get("datas") or attachment_data.get("raw") or ""
        raw_bytes = (
            raw_b64 if isinstance(raw_b64, (bytes, bytearray)) else base64.b64decode(raw_b64)
        )
        locked_bytes = lock_pdf_acroform(raw_bytes)
        att = self.env["ir.attachment"].create(
            {
                "name": attachment_data.get("name") or "Document.pdf",
                "raw": locked_bytes,
                "mimetype": "application/pdf",
                "res_model": "sign.document",
            }
        )
        doc = self.create(
            {
                "attachment_id": att.id,
                "template_id": int(template_id),
                "sequence": sequence,
            }
        )
        tpl = doc.template_id
        if tpl.name == "New Template" and doc.name:
            tpl.name = doc.name
        return doc

    def update_attachment_name(self, new_name):
        self.ensure_one()
        cleaned = (new_name or "").strip()
        if not cleaned:
            raise ValidationError(_("Document filename cannot be empty."))
        self.attachment_id.sudo().write({"name": cleaned})
        return cleaned

    def get_radio_sets_dict(self):
        self.ensure_one()
        result = {}
        for item in self.sign_item_ids.filtered("radio_set_id"):
            rset_id = item.radio_set_id.id
            result.setdefault(rset_id, []).append(item.id)
        return result

    def render_document_with_items(self, item_values_list):
        """Stamp ``item_values_list`` onto this PDF document and return PDF bytes."""
        self.ensure_one()
        base_bytes = as_raw_bytes(self.attachment_id.raw)
        if not base_bytes:
            return b""
        overlay, regions = build_items_overlay_pdf(base_bytes, item_values_list)
        return merge_overlay_incremental(base_bytes, overlay, regions, title="Sign Values")

    def _render_log_hash_overlay(self, pdf_bytes, log_hash):
        self.ensure_one()
        if not log_hash:
            return pdf_bytes
        overlay, regions = build_hash_overlay_pdf(pdf_bytes, log_hash)
        return merge_overlay_incremental(pdf_bytes, overlay, regions, title="Certificate Key")

    def render_certificate_signature_widget(self, company):
        self.ensure_one()
        return build_cert_seal_overlay_pdf(company)
