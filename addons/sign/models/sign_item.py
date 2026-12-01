# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

READONLY_FORBIDDEN_TYPES = frozenset({"signature", "initial", "selection", "checkbox", "radio"})

DEFAULT_DIMENSIONS = {
    "signature": (0.200, 0.050),
    "initial": (0.085, 0.030),
    "textarea": (0.250, 0.080),
    "checkbox": (0.018, 0.015),
    "radio": (0.018, 0.015),
    "selection": (0.180, 0.025),
    "strikethrough": (0.200, 0.018),
    "stamp": (0.200, 0.075),
    "date": (0.150, 0.020),
}

TEXT_FIELD_WIDTHS = {
    "short_text": 0.100,
    "regular_text": 0.180,
    "long_text": 0.300,
}


class SignItemType(models.Model):
    _name = "sign.item.type"
    _description = "Signature Field Type"
    _order = "custom asc, id asc"

    active = fields.Boolean(default=True)
    name = fields.Char(string="Field Name", required=True, translate=True)
    icon = fields.Char(string="Icon", default="text_fields")
    item_type = fields.Selection(
        [
            ("signature", "Signature"),
            ("initial", "Initial"),
            ("text", "Text"),
            ("textarea", "Multiline Text"),
            ("checkbox", "Checkbox"),
            ("radio", "Radio"),
            ("selection", "Selection"),
            ("strikethrough", "Strikethrough"),
            ("stamp", "Stamp"),
            ("date", "Date"),
        ],
        string="Type",
        required=True,
        default="text",
    )
    tip = fields.Char(string="Tip", required=True, translate=True, default="Fill in")
    placeholder = fields.Char(string="Placeholder", translate=True)
    field_size = fields.Selection(
        [
            ("short_text", "Short Text"),
            ("regular_text", "Regular Text"),
            ("long_text", "Long Text"),
        ],
        string="Field Size",
        default="regular_text",
    )
    default_width = fields.Float(
        string="Default Width",
        digits=(4, 3),
        compute="_compute_default_dimensions",
        store=True,
        readonly=False,
    )
    default_height = fields.Float(
        string="Default Height",
        digits=(4, 3),
        compute="_compute_default_dimensions",
        store=True,
        readonly=False,
    )
    model_id = fields.Many2one(
        "ir.model",
        string="Linked to",
        domain=[("model", "!=", "sign.request"), ("is_mail_thread", "=", True)],
        ondelete="set null",
    )
    model_name = fields.Char(related="model_id.model", string="Model Name", readonly=True)
    auto_field = fields.Char(string="Linked field", groups="base.group_system")
    auto_write = fields.Boolean(string="Update Field", default=False, groups="base.group_system")
    required = fields.Boolean(
        string="Mandatory",
        compute="_compute_required",
        store=True,
        readonly=False,
    )
    alignment = fields.Selection(
        [("left", "Left"), ("center", "Center"), ("right", "Right")],
        string="Alignment",
        default="left",
        required=True,
    )
    constant = fields.Boolean(string="Read-only", default=False)
    custom = fields.Boolean(string="Custom Item Type", default=True, readonly=True)
    shared = fields.Boolean(string="Shared", default=False)
    authorized_users = fields.Many2many(
        "res.users",
        "sign_item_type_res_users_rel",
        "sign_item_type_id",
        "res_users_id",
        string="Authorized Users",
        readonly=True,
    )
    authorized_group_ids = fields.Many2many(
        "res.groups",
        "sign_item_type_res_groups_rel",
        "sign_item_type_id",
        "res_groups_id",
        string="Used by",
    )

    @api.depends("item_type", "field_size")
    def _compute_default_dimensions(self):
        for rec in self:
            if rec.item_type == "text":
                rec.default_width = TEXT_FIELD_WIDTHS.get(rec.field_size or "regular_text", 0.180)
                rec.default_height = 0.020
            else:
                w, h = DEFAULT_DIMENSIONS.get(rec.item_type or "text", (0.180, 0.020))
                rec.default_width = w
                rec.default_height = h

    @api.depends("item_type")
    def _compute_required(self):
        for rec in self:
            rec.required = rec.item_type not in ("checkbox", "strikethrough", "textarea")

    @api.constrains("constant", "item_type")
    def _check_constant_type(self):
        for rec in self:
            if rec.constant and rec.item_type in READONLY_FORBIDDEN_TYPES:
                raise ValidationError(
                    _("Read-only mode cannot be enabled on %s fields.", rec.item_type)
                )

    @api.constrains("model_id", "auto_field", "auto_write", "item_type")
    def _check_auto_field(self):
        for rec in self:
            if rec.auto_write and not (rec.model_id and rec.auto_field):
                raise ValidationError(
                    _("Select both a linked model and linked field before enabling Update Field.")
                )
            if rec.model_id and rec.item_type not in ("text", "textarea", "date", "stamp"):
                raise ValidationError(
                    _("Model auto-fill is supported only on text, multiline, date, or stamp types.")
                )
            if rec.model_id and rec.auto_field and rec.auto_field != "stamp":
                model_obj = self.env.get(rec.model_id.model)
                if model_obj is None:
                    raise ValidationError(_("Linked model %s is unavailable.", rec.model_id.model))
                cur = model_obj
                for part in rec.auto_field.split("."):
                    fobj = cur._fields.get(part)
                    if not fobj:
                        raise ValidationError(
                            _("Field '%s' does not exist on model '%s'.", part, cur._name)
                        )
                    if rec.auto_write and fobj.type in ("one2many", "many2many"):
                        raise ValidationError(
                            _("Update Field cannot traverse multi-record relation '%s'.", part)
                        )
                    if fobj.relational and fobj.comodel_name in self.env:
                        cur = self.env[fobj.comodel_name]

    def write(self, vals):
        if vals.get("auto_write") and len(self) > 1:
            raise UserError(_("Update Field must be enabled one field type at a time."))
        return super().write(vals)

    @api.model
    def _seed_builtin_types(self):
        """Ensure all 14 standard signature field definitions exist with stable XMLIDs."""
        partner_model = self.env["ir.model"]._get("res.partner")
        specs = [
            (
                "sign_item_type_signature",
                "Signature",
                "signature",
                "edit_square",
                "Sign it",
                "Signature",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_initial",
                "Initials",
                "initial",
                "edit_square",
                "Initial it",
                "Initials",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_name",
                "Name",
                "text",
                "person",
                "Fill in",
                "Name",
                True,
                partner_model.id,
                "name",
            ),
            (
                "sign_item_type_email",
                "Email",
                "text",
                "mail",
                "Fill in",
                "Email",
                True,
                partner_model.id,
                "email",
            ),
            (
                "sign_item_type_phone",
                "Phone",
                "text",
                "phone",
                "Fill in",
                "Phone",
                True,
                partner_model.id,
                "phone",
            ),
            (
                "sign_item_type_company",
                "Company",
                "text",
                "business",
                "Fill in",
                "Company",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_text",
                "Text",
                "text",
                "text_fields",
                "Fill in",
                "Text",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_textarea",
                "Multiline",
                "textarea",
                "menu",
                "Fill in",
                "Multiline Text",
                False,
                False,
                False,
            ),
            (
                "sign_item_type_checkbox",
                "Checkbox",
                "checkbox",
                "check_box",
                "Mark it",
                "Checkbox",
                False,
                False,
                False,
            ),
            (
                "sign_item_type_radio",
                "Radio",
                "radio",
                "radio_button_checked",
                "Select an option",
                "Radio",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_selection",
                "Selection",
                "selection",
                "keyboard_arrow_down",
                "Select an option",
                "Selection",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_date",
                "Date",
                "date",
                "calendar_today",
                "Fill in",
                "Date",
                True,
                False,
                False,
            ),
            (
                "sign_item_type_strikethrough",
                "Strikethrough",
                "strikethrough",
                "strikethrough_s",
                "Strike it",
                "Strikethrough",
                False,
                False,
                False,
            ),
            (
                "sign_item_type_stamp",
                "Stamp",
                "stamp",
                "edit_square",
                "Stamp it",
                "Stamp",
                True,
                False,
                "stamp",
            ),
        ]
        imd = self.env["ir.model.data"].sudo()
        for xmlid, label, kind, icon, tip, ph, req, mid, auto_f in specs:
            if self.env.ref(f"sign.{xmlid}", raise_if_not_found=False):
                continue
            vals = {
                "name": label,
                "item_type": kind,
                "icon": icon,
                "tip": tip,
                "placeholder": ph,
                "required": req,
                "custom": False,
            }
            if mid:
                vals["model_id"] = mid
            if auto_f:
                vals["auto_field"] = auto_f
            rec = self.sudo().create(vals)
            imd.create(
                {
                    "module": "sign",
                    "name": xmlid,
                    "model": "sign.item.type",
                    "res_id": rec.id,
                    "noupdate": True,
                }
            )
        return True

    @api.model
    def get_sidebar_item_types(self, template_id, domain=None):
        """Return visible field types plus any types already placed on ``template_id``."""
        base_dom = list(domain or [])
        visible = self.search(base_dom)
        if template_id:
            tpl = self.env["sign.template"].browse(int(template_id)).exists()
            if tpl:
                placed_types = tpl.sudo().sign_item_ids.mapped("type_id")
                visible = visible | placed_types
        return [
            {
                "id": t.id,
                "name": t.name,
                "icon": t.icon or "text_fields",
                "item_type": t.item_type,
                "tip": t.tip or "Fill in",
                "placeholder": t.placeholder or t.name,
                "default_width": t.default_width,
                "default_height": t.default_height,
                "required": t.required,
                "alignment": t.alignment,
                "constant": t.constant,
                "custom": t.custom,
                "auto_field": t.sudo().auto_field or "",
            }
            for t in visible
        ]


class SignItemRole(models.Model):
    _name = "sign.item.role"
    _description = "Signature Role"
    _order = "sequence asc, id asc"

    name = fields.Char(string="Name", required=True, translate=True)
    default = fields.Boolean(string="Default Role", default=False)
    sequence = fields.Integer(default=10)
    auth_method = fields.Selection(
        [("sms", "Unique Code via SMS")],
        string="Authentication",
    )
    change_authorized = fields.Boolean(string="Can Delegate", default=False)
    assign_to = fields.Many2one("res.partner", string="Linked to", ondelete="set null")
    signer_type = fields.Selection(
        [("fixed", "Fixed Signer"), ("linked_field", "Linked Partner Field")],
        string="Signer Type",
        default="fixed",
        required=True,
    )
    sign_action_partner_id = fields.Many2one(
        "res.partner", string="Fixed Signer", ondelete="set null"
    )
    ir_actions_server_id = fields.Many2one(
        "ir.actions.server", string="Server Action", ondelete="cascade"
    )
    linked_field_id = fields.Many2one(
        "ir.model.fields",
        string="Partner Field",
        domain=[("relation", "=", "res.partner")],
        ondelete="set null",
    )
    item_ids = fields.One2many("sign.item", "responsible_id", string="Signature Items")
    requires_external_signature = fields.Boolean(
        compute="_compute_requires_external_signature",
        string="Requires External Signature",
    )

    def _compute_requires_external_signature(self):
        for rec in self:
            rec.requires_external_signature = False

    @api.ondelete(at_uninstall=False)
    def _unlink_except_protected_roles(self):
        for rec in self:
            if rec.default:
                raise UserError(_("The default signer role '%s' cannot be deleted.", rec.name))
            if rec.ir_actions_server_id:
                raise UserError(
                    _("Role '%s' is linked to a Server Action and cannot be deleted.", rec.name)
                )


class SignItemOption(models.Model):
    _name = "sign.item.option"
    _description = "Signature Selection Option"
    _rec_name = "value"

    _unique_value = models.Constraint(
        "UNIQUE(value)",
        "Selection option values must be unique.",
    )

    value = fields.Text(string="Option", required=True, readonly=True)

    @api.model
    def get_selection_ids_from_value(self, options):
        """Return ordered option IDs creating any missing option strings."""
        ids = []
        for raw in options or []:
            text = str(raw).strip()
            if not text:
                continue
            existing = self.sudo().search([("value", "=", text)], limit=1)
            if not existing:
                existing = self.sudo().create({"value": text})
            ids.append(existing.id)
        return ids


class SignItemRadioSet(models.Model):
    _name = "sign.item.radio.set"
    _description = "Signature Radio Button Group"

    radio_items = fields.One2many("sign.item", "radio_set_id", string="Radio Buttons")
    num_options = fields.Integer(
        string="Number of Options",
        compute="_compute_num_options",
    )

    @api.depends("radio_items")
    def _compute_num_options(self):
        for rec in self:
            rec.num_options = len(rec.radio_items)


class SignItem(models.Model):
    _name = "sign.item"
    _description = "Signature Field"
    _order = "page asc, posY asc, posX asc, id asc"

    document_id = fields.Many2one(
        "sign.document",
        string="Document",
        required=True,
        index=True,
        ondelete="cascade",
    )
    template_id = fields.Many2one(
        "sign.template",
        string="Template",
        related="document_id.template_id",
        store=True,
        index=True,
        readonly=True,
    )
    type_id = fields.Many2one(
        "sign.item.type",
        string="Type",
        required=True,
        ondelete="restrict",
    )
    required = fields.Boolean(string="Mandatory field", default=True)
    responsible_id = fields.Many2one(
        "sign.item.role",
        string="Responsible",
        index=True,
        ondelete="restrict",
    )
    option_ids = fields.Many2many(
        "sign.item.option",
        "sign_item_option_rel",
        "sign_item_id",
        "sign_item_option_id",
        string="Selection Options",
    )
    radio_set_id = fields.Many2one(
        "sign.item.radio.set",
        string="Radio Set",
        index="btree_not_null",
        ondelete="cascade",
    )
    num_options = fields.Integer(related="radio_set_id.num_options", readonly=True)
    name = fields.Char(string="Placeholder")
    page = fields.Integer(string="Page", required=True, default=1)
    posX = fields.Float(string="Position X", digits=(4, 3), required=True, default=0.100)
    posY = fields.Float(string="Position Y", digits=(4, 3), required=True, default=0.100)
    width = fields.Float(string="Width", digits=(4, 3), required=True, default=0.180)
    height = fields.Float(string="Height", digits=(4, 3), required=True, default=0.025)
    alignment = fields.Char(string="Alignment", required=True, default="left")
    constant = fields.Boolean(string="Read-only", default=False)
    transaction_id = fields.Integer(string="Transaction ID", copy=False, default=0)

    @api.constrains("constant", "type_id")
    def _check_constant_allowed(self):
        for item in self:
            if item.constant and item.type_id.item_type in READONLY_FORBIDDEN_TYPES:
                raise ValidationError(
                    _("Read-only cannot be enabled on %s fields.", item.type_id.name)
                )

    @api.constrains("posX", "posY", "width", "height")
    def _check_bounds(self):
        for item in self:
            if item.page < 0:
                continue
            if item.width <= 0 or item.height <= 0:
                raise ValidationError(_("Field dimensions must be strictly positive."))

    @api.model_create_multi
    def create(self, vals_list):
        default_role = self.env.ref("sign.sign_item_role_default", raise_if_not_found=False)
        for vals in vals_list:
            if not vals.get("responsible_id") and default_role:
                vals["responsible_id"] = default_role.id
            if not vals.get("name") and vals.get("type_id"):
                t = self.env["sign.item.type"].browse(vals["type_id"])
                vals["name"] = t.placeholder or t.name
        records = super().create(vals_list)
        records._sync_custom_type_authorization()
        return records

    def write(self, vals):
        for rec in self:
            if rec.template_id.has_sign_requests and not self.env.context.get("skip_lock_check"):
                raise UserError(
                    _(
                        "This template already has linked signature requests and is locked. "
                        "Duplicate it to modify fields."
                    )
                )
        res = super().write(vals)
        if "type_id" in vals:
            self._sync_custom_type_authorization()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        if self.env.context.get("skip_lock_check"):
            return
        for rec in self:
            if rec.template_id.has_sign_requests:
                raise UserError(
                    _("Cannot delete fields from a template that already has signature requests.")
                )

    def _sync_custom_type_authorization(self):
        for item in self.sudo():
            if item.type_id.custom and item.template_id.authorized_ids:
                item.type_id.authorized_users |= item.template_id.authorized_ids
