# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import functools
import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)

FORBIDDEN_APPROVAL_METHODS = frozenset({"create", "write", "unlink"})
APPROVAL_BYPASS_KEY = "_studio_approval_bypass"
DRAFT_RESET_SPEC = {
    "sale.order": ("state", "draft"),
    "purchase.order": ("state", "draft"),
    "account.move": ("state", "draft"),
}


class StudioApprovalRule(models.Model):
    _name = "studio.approval.rule"
    _inherit = ["studio.mixin", "mail.thread"]
    _description = "Studio Approval Rule"
    _order = "notification_order asc, id asc"

    _method_or_action_together = models.Constraint(
        "CHECK((method IS NOT NULL AND action_id IS NULL) "
        "OR (method IS NULL AND action_id IS NOT NULL))",
        "An approval rule must target either a method or an action, never both or neither.",
    )

    active = fields.Boolean(default=True, tracking=True)
    model_id = fields.Many2one(
        "ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
    )
    model_name = fields.Char(
        string="Model Name",
        related="model_id.model",
        store=True,
        index=True,
        readonly=True,
    )
    method = fields.Char(string="Method")
    action_id = fields.Many2one(
        "ir.actions.actions",
        string="Action",
        ondelete="cascade",
    )
    action_xmlid = fields.Char(
        string="Action XML ID",
        related="action_id.xml_id",
        readonly=True,
    )
    name = fields.Char(string="Rule Name")
    message = fields.Char(string="Description", translate=True)
    approver_log_ids = fields.One2many(
        "studio.approval.rule.approver",
        "rule_id",
        string="Approver Log",
    )
    approver_ids = fields.Many2many(
        "res.users",
        string="Approvers",
        compute="_compute_approver_ids",
        inverse="_inverse_approver_ids",
        domain="[('share', '=', False), ('id', '!=', 1)]",
        tracking=True,
    )
    approval_group_id = fields.Many2one(
        "res.groups",
        string="Approver Group",
        tracking=True,
    )
    users_to_notify = fields.Many2many(
        "res.users",
        relation="approval_rule_users_to_notify_rel",
        column1="rule_id",
        column2="user_id",
        string="Users to Notify",
        domain="[('share', '=', False), ('id', '!=', 1)]",
    )
    notification_order = fields.Selection(
        [(str(i), str(i)) for i in range(1, 10)],
        string="Approval Order",
        default="1",
        required=True,
        group_expand="_read_group_notification_order",
    )
    exclusive_user = fields.Boolean(
        string="Exclusive Approval",
        default=False,
        help=(
            "Prevent the same person from approving both this step and another step "
            "on the same button."
        ),
    )
    domain = fields.Char(string="Domain")
    conditional = fields.Boolean(
        string="Conditional Rule",
        compute="_compute_conditional",
    )
    can_validate = fields.Boolean(
        string="Can Validate",
        compute="_compute_can_validate",
    )
    kanban_color = fields.Integer(
        string="Kanban Color",
        compute="_compute_can_validate",
    )
    entry_ids = fields.One2many(
        "studio.approval.entry",
        "rule_id",
        string="Entries",
    )
    entries_count = fields.Integer(
        string="Number of Entries",
        compute="_compute_entries_count",
    )
    parent_id = fields.Many2one(
        "studio.approval.rule",
        string="Parent Rule",
        ondelete="cascade",
        index="btree_not_null",
    )
    child_ids = fields.One2many(
        "studio.approval.rule",
        "parent_id",
        string="Child Rules",
    )

    @api.model
    def _read_group_notification_order(self, values, domain):
        return ["1", "2", "3", "4"]

    @api.depends("approver_log_ids.user_id", "approver_log_ids.date_to")
    def _compute_approver_ids(self):
        today = fields.Date.context_today(self)
        for rule in self.sudo():
            valid_logs = rule.approver_log_ids.filtered(
                lambda lg: not lg.date_to or lg.date_to >= today
            )
            rule.approver_ids = valid_logs.mapped("user_id")

    def _inverse_approver_ids(self):
        log_model = self.env["studio.approval.rule.approver"].sudo()
        for rule in self:
            direct_logs = rule.sudo().approver_log_ids.filtered(lambda lg: not lg.is_delegation)
            wanted_ids = set(rule.approver_ids.ids)
            existing_ids = set(direct_logs.mapped("user_id").ids)
            to_drop = direct_logs.filtered(
                lambda lg, kept=wanted_ids: lg.user_id.id not in kept
            )
            if to_drop:
                to_drop.unlink()
            to_add = wanted_ids - existing_ids
            if to_add:
                log_model.create(
                    [
                        {
                            "rule_id": rule.id,
                            "user_id": uid,
                            "is_delegation": False,
                        }
                        for uid in to_add
                    ]
                )

    @api.depends("domain")
    def _compute_conditional(self):
        for rule in self:
            raw = (rule.domain or "").strip()
            rule.conditional = bool(raw and raw != "[]")

    @api.depends("approver_ids", "approval_group_id")
    @api.depends_context("uid")
    def _compute_can_validate(self):
        cur_user = self.env.user
        cur_groups = set(cur_user.sudo().all_group_ids.ids)
        for rule in self:
            allowed = False
            if cur_user.id in rule.sudo().approver_ids.ids:
                allowed = True
            elif rule.approval_group_id and rule.approval_group_id.id in cur_groups:
                allowed = True
            rule.can_validate = allowed
            rule.kanban_color = 7 if allowed else 0

    @api.depends("entry_ids")
    def _compute_entries_count(self):
        for rule in self:
            rule.entries_count = len(rule.sudo().entry_ids)

    @api.constrains("model_id", "method", "action_id", "parent_id")
    def _check_approval_target(self):
        for rule in self:
            if rule.model_name == "studio.approval.rule":
                raise ValidationError(
                    _("Approval rules cannot be attached to the Approval Rule model itself.")
                )
            if rule.parent_id and rule.parent_id.model_id != rule.model_id:
                raise ValidationError(
                    _("A blocking child rule must target the same model as its parent rule.")
                )
            if rule.method:
                meth = rule.method.strip()
                if meth.startswith("_") or meth in FORBIDDEN_APPROVAL_METHODS:
                    raise ValidationError(
                        _("Method '%s' cannot be governed by an approval rule.", meth)
                    )
                if rule.model_name in self.env:
                    target_cls = type(self.env[rule.model_name])
                    attr = getattr(target_cls, meth, None)
                    if not callable(attr):
                        raise ValidationError(
                            _("Method '%s' does not exist on model '%s'.", meth, rule.model_name)
                        )

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        created._make_automated_actions()
        created._post_create_delete()
        self._update_registry()
        return created

    def write(self, vals):
        protected = {"model_id", "method", "action_id"}
        if protected & set(vals.keys()):
            for rule in self:
                if rule.sudo().entry_ids:
                    raise UserError(
                        _(
                            "Cannot change the target model, method, or action of an approval rule "
                            "that already has recorded decisions."
                        )
                    )
        ok = super().write(vals)
        if {"active", "model_id", "method", "action_id"} & set(vals.keys()):
            self._post_create_delete()
            self._update_registry()
        return ok

    def unlink(self):
        for rule in self:
            if rule.sudo().entry_ids:
                raise UserError(
                    _(
                        "This approval rule already has historical decisions and cannot be "
                        "deleted. Archive it instead."
                    )
                )
        affected_models = set(self.mapped("model_name"))
        res = super().unlink()
        if affected_models:
            self._post_create_delete_for_models(affected_models)
            self._update_registry()
        return res

    def _make_automated_actions(self):
        """Provision draft-reset automations for Sales, Purchase, and Accounting."""
        auto_model = self.env["base.automation"].sudo()
        server_action_model = self.env["ir.actions.server"].sudo()
        for rule in self:
            spec = DRAFT_RESET_SPEC.get(rule.model_name)
            if not spec or rule.model_name not in self.env:
                continue
            state_field_name, draft_val = spec
            model_rec = rule.model_id
            auto_name = f"Studio Approval Reset on Draft ({rule.model_name})"
            if auto_model.search_count([("model_id", "=", model_rec.id), ("name", "=", auto_name)]):
                continue
            state_fld = (
                self.env["ir.model.fields"]
                .sudo()
                .search([("model_id", "=", model_rec.id), ("name", "=", state_field_name)], limit=1)
            )
            if not state_fld:
                continue
            action = server_action_model.create(
                {
                    "name": auto_name,
                    "model_id": model_rec.id,
                    "state": "code",
                    "code": "env['studio.approval.entry']._delete_entries(records)",
                }
            )
            auto_model.create(
                {
                    "name": auto_name,
                    "model_id": model_rec.id,
                    "trigger": "on_create_or_write",
                    "trigger_field_ids": [(6, 0, [state_fld.id])],
                    "filter_domain": f"[('{state_field_name}', '=', '{draft_val}')]",
                    "action_server_ids": [(6, 0, [action.id])],
                }
            )

    def _post_create_delete(self):
        self._post_create_delete_for_models(set(self.mapped("model_name")))

    @api.model
    def _post_create_delete_for_models(self, model_names):
        """Manage accounting bypass guards when posting/payment approval rules change (R7)."""
        if "account.move" not in model_names or "account.move" not in self.env:
            return
        sudo_self = self.sudo()
        has_post_rule = bool(
            sudo_self.search_count(
                [
                    ("active", "=", True),
                    ("model_name", "=", "account.move"),
                    ("method", "=", "action_post"),
                    ("parent_id", "=", False),
                ]
            )
        )
        post_action = self.env.ref("account.action_validate_account_move", raise_if_not_found=False)
        if post_action:
            move_model = (
                self.env["ir.model"].sudo().search([("model", "=", "account.move")], limit=1)
            )
            if has_post_rule and post_action.binding_model_id:
                post_action.sudo().write({"binding_model_id": False})
            elif not has_post_rule and not post_action.binding_model_id and move_model:
                post_action.sudo().write({"binding_model_id": move_model.id})

    # ---- Dynamic server-side method interception (R6) ----

    def _register_hook(self):
        super()._register_hook()
        self._install_approval_wrappers()

    def _unregister_hook(self):
        self._remove_approval_wrappers()
        super()._unregister_hook()

    @api.model
    def _update_registry(self):
        self._remove_approval_wrappers()
        self._install_approval_wrappers()

    @api.model
    def _remove_approval_wrappers(self):
        for model_cls in list(self.env.registry.models.values()):
            wrapped_map = getattr(model_cls, "_studio_approval_originals", None)
            if not wrapped_map:
                continue
            for meth_name, orig_fn in list(wrapped_map.items()):
                setattr(model_cls, meth_name, orig_fn)
            wrapped_map.clear()

    @api.model
    def _install_approval_wrappers(self):
        try:
            rules = self.sudo().search([("active", "=", True), ("method", "!=", False)])
        except Exception:
            return
        targets = {(r.model_name, r.method) for r in rules if r.model_name and r.method}
        for model_name, method_name in targets:
            model_cls = self.env.registry.models.get(model_name)
            if not model_cls:
                continue
            wrapped_map = getattr(model_cls, "_studio_approval_originals", None)
            if wrapped_map is None:
                wrapped_map = {}
                model_cls._studio_approval_originals = wrapped_map
            if method_name in wrapped_map:
                continue
            orig_fn = getattr(model_cls, method_name, None)
            if not callable(orig_fn):
                continue

            @functools.wraps(orig_fn)
            def _make_wrapper(orig, m_name, fn_name):
                def _guarded(records, *args, **kwargs):
                    if (
                        records.env.su
                        or records.env.context.get(APPROVAL_BYPASS_KEY)
                        or not records
                    ):
                        return orig(records, *args, **kwargs)
                    rule_env = records.env["studio.approval.rule"]
                    for rec in records:
                        check = rule_env.check_approval(m_name, rec.id, method=fn_name)
                        if not check.get("approved"):
                            return check.get("notification") or False
                    return orig(
                        records.with_context(**{APPROVAL_BYPASS_KEY: True}),
                        *args,
                        **kwargs,
                    )

                return _guarded

            wrapped_map[method_name] = orig_fn
            setattr(model_cls, method_name, _make_wrapper(orig_fn, model_name, method_name))

    # ---- Runtime Approval RPCs ----

    def _rule_applies_to_record(self, record):
        self.ensure_one()
        raw = (self.domain or "").strip()
        if not raw or raw == "[]":
            return True
        try:
            dom = safe_eval(raw, {"uid": self.env.uid})
            return bool(record.sudo().filtered_domain(dom))
        except Exception as err:
            _logger.warning("Invalid domain on approval rule %s: %s", self.id, err)
            return True

    def _matching_rules(self, model_name, method=False, action_id=False):
        dom = [("active", "=", True), ("model_name", "=", model_name)]
        if method:
            dom.append(("method", "=", method))
        elif action_id:
            dom.append(("action_id", "=", int(action_id)))
        else:
            return self.browse()
        return self.sudo().search(dom, order="notification_order asc, id asc")

    @api.model
    def _lock_rules(self, rules):
        if rules:
            self.env.cr.execute(
                "SELECT id FROM studio_approval_rule WHERE id IN %s FOR UPDATE",
                [tuple(rules.ids)],
            )

    @api.model
    def create_rule(self, model, method=False, action_id=False, notification_order="1"):
        if not self.env.is_system():
            raise AccessError(_("Only System Administrators can create approval rules."))
        model_rec = self.env["ir.model"].sudo().search([("model", "=", model)], limit=1)
        if not model_rec:
            raise UserError(_("Model '%s' was not found.", model))
        vals = {
            "model_id": model_rec.id,
            "notification_order": str(notification_order or "1"),
            "name": _("Approval for %s", method or action_id),
        }
        if method:
            vals["method"] = method
        elif action_id:
            vals["action_id"] = int(action_id)
        rule = self.with_context(studio=True).create(vals)
        return rule.id

    @api.model
    def get_approval_spec(self, args_list):
        """Return rule metadata and entry state for one or more button requests.

        ``args_list`` is a list of tuples ``(model, method, action_id, res_id)``.
        """
        result = {"all_rules": {}, "groups": []}
        entry_model = self.env["studio.approval.entry"].sudo()
        for item in args_list or []:
            model_name, method, action_id, res_id = item
            rules = self._matching_rules(model_name, method=method, action_id=action_id)
            record = (
                self.env[model_name].browse(int(res_id)).exists()
                if res_id and model_name in self.env
                else None
            )
            applicable = []
            for rule in rules:
                if record and not rule._rule_applies_to_record(record):
                    continue
                applicable.append(rule)
                if rule.id not in result["all_rules"]:
                    result["all_rules"][rule.id] = {
                        "id": rule.id,
                        "name": rule.name or "",
                        "message": rule.message or "",
                        "domain": rule.domain or "",
                        "conditional": rule.conditional,
                        "exclusive_user": rule.exclusive_user,
                        "notification_order": rule.notification_order,
                        "can_validate": rule.with_user(self.env.user).can_validate,
                        "parent_id": rule.parent_id.id or False,
                        "approval_group_id": (
                            [rule.approval_group_id.id, rule.approval_group_id.display_name]
                            if rule.approval_group_id
                            else False
                        ),
                        "approver_ids": [{"id": u.id, "name": u.name} for u in rule.approver_ids],
                        "users_to_notify": [
                            {"id": u.id, "name": u.name} for u in rule.users_to_notify
                        ],
                    }

            entries_data = []
            if res_id and applicable:
                entries = entry_model.search(
                    [
                        ("rule_id", "in", [r.id for r in applicable]),
                        ("model", "=", model_name),
                        ("res_id", "=", int(res_id)),
                    ]
                )
                for ent in entries:
                    entries_data.append(
                        {
                            "id": ent.id,
                            "rule_id": ent.rule_id.id,
                            "approved": ent.approved,
                            "user_id": [ent.user_id.id, ent.user_id.name],
                            "write_date": fields.Datetime.to_string(ent.write_date)
                            if ent.write_date
                            else False,
                        }
                    )

            result["groups"].append(
                {
                    "model": model_name,
                    "method": method or False,
                    "action_id": action_id or False,
                    "res_id": res_id or False,
                    "rules": [r.id for r in applicable],
                    "entries": entries_data,
                }
            )
        return result

    def _has_exclusive_conflict(self, res_id, user_id, target_rules):
        self.ensure_one()
        entry_model = self.env["studio.approval.entry"].sudo()
        other_entries = entry_model.search(
            [
                ("rule_id", "in", target_rules.ids),
                ("rule_id", "!=", self.id),
                ("model", "=", self.model_name),
                ("res_id", "=", int(res_id)),
                ("user_id", "=", user_id),
            ]
        )
        if not other_entries:
            return False
        if self.exclusive_user:
            return True
        return any(ent.rule_id.exclusive_user for ent in other_entries)

    def _create_request(self, res_id):
        """Schedule To-Do activities for approvers of ``self`` on ``res_id``."""
        req_model = self.env["studio.approval.request"].sudo()
        todo_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        for rule in self.sudo():
            if rule.model_name not in self.env:
                continue
            rec = self.env[rule.model_name].sudo().browse(int(res_id)).exists()
            if not rec or not hasattr(rec, "activity_schedule"):
                continue
            target_users = rule.approver_ids
            if not target_users and rule.approval_group_id:
                target_users = rule.approval_group_id.user_ids.filtered(lambda u: not u.share)
            existing_reqs = req_model.search(
                [("rule_id", "=", rule.id), ("res_id", "=", int(res_id))]
            )
            already_assigned = set(existing_reqs.mapped("mail_activity_id.user_id").ids)
            for approver in target_users:
                if approver.id in already_assigned:
                    continue
                act = rec.activity_schedule(
                    activity_type_id=todo_type.id if todo_type else False,
                    summary=rule.message or _("Approval requested"),
                    user_id=approver.id,
                )
                req_model.create(
                    {
                        "mail_activity_id": act.id,
                        "rule_id": rule.id,
                        "res_id": int(res_id),
                    }
                )

    def _unlink_request(self, res_id):
        req_model = self.env["studio.approval.request"].sudo()
        reqs = req_model.search([("rule_id", "in", self.ids), ("res_id", "=", int(res_id))])
        if reqs:
            activities = reqs.mapped("mail_activity_id").exists()
            if activities:
                activities.with_context(_from_approval_cleanup=True).action_feedback(
                    feedback=_("Approval step resolved.")
                )
            reqs.exists().unlink()

    def _escalate_next_step(self, res_id, all_applicable):
        entry_model = self.env["studio.approval.entry"].sudo()
        approved_ids = set(
            entry_model.search(
                [
                    ("rule_id", "in", all_applicable.ids),
                    ("model", "=", all_applicable[0].model_name),
                    ("res_id", "=", int(res_id)),
                    ("approved", "=", True),
                ]
            )
            .mapped("rule_id")
            .ids
        )
        orders = sorted({int(r.notification_order or "1") for r in all_applicable})
        for order in orders:
            step_rules = all_applicable.filtered(
                lambda r, o=order: int(r.notification_order or "1") == o
            )
            pending = step_rules.filtered(lambda r: r.id not in approved_ids)
            if pending:
                pending._create_request(res_id)
                break

    @api.model
    def get_missing_approvals(self, model, res_id, method=False, action_id=False):
        rules = self._matching_rules(model, method=method, action_id=action_id)
        if not rules or model not in self.env:
            return self.browse()
        record = self.env[model].browse(int(res_id)).exists()
        if not record:
            return self.browse()
        applicable = rules.filtered(lambda r: r._rule_applies_to_record(record))
        if not applicable:
            return self.browse()
        approved_ids = set(
            self.env["studio.approval.entry"]
            .sudo()
            .search(
                [
                    ("rule_id", "in", applicable.ids),
                    ("model", "=", model),
                    ("res_id", "=", int(res_id)),
                    ("approved", "=", True),
                ]
            )
            .mapped("rule_id")
            .ids
        )
        return applicable.filtered(lambda r: r.id not in approved_ids)

    @api.model
    def check_approval(self, model, res_id, method=False, action_id=False):
        """Evaluate all applicable approval rules for a button click / method call.

        An operation with no governing rule returns immediately as approved without
        requiring write access on the record.  When at least one rule exists for the
        operation, write access on the underlying record is required before evaluating
        rule domains and entries.
        """
        rules = self._matching_rules(model, method=method, action_id=action_id)
        if not rules:
            return {"approved": True, "rules": [], "entries": []}
        self._lock_rules(rules)
        record = self.env[model].browse(int(res_id)).exists()
        if not record:
            return {"approved": True, "rules": [], "entries": []}
        record.check_access("write")
        applicable = rules.filtered(lambda r: r._rule_applies_to_record(record))
        if not applicable:
            return {"approved": True, "rules": [], "entries": []}

        # Blocking child rule always denies direct bypass
        blocked_parent = applicable.filtered("parent_id")
        if blocked_parent:
            return {
                "approved": False,
                "notification": {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "type": "danger",
                        "title": _("Approval Required"),
                        "message": _(
                            "This action is blocked because an approval rule governs the "
                            "primary workflow."
                        ),
                    },
                },
            }

        entry_model = self.env["studio.approval.entry"].sudo()
        entries = entry_model.search(
            [
                ("rule_id", "in", applicable.ids),
                ("model", "=", model),
                ("res_id", "=", int(res_id)),
            ]
        )
        entry_by_rule = {e.rule_id.id: e for e in entries}

        # Auto-approve eligible pending rules sequentially by step (notification_order);
        # do not auto-approve a later step while an earlier step remains incomplete.
        step_orders = sorted({int(r.notification_order or "1") for r in applicable})
        for step_order in step_orders:
            step_rules = applicable.filtered(
                lambda r, o=step_order: int(r.notification_order or "1") == o
            )
            step_complete = True
            for rule in step_rules:
                if rule.id in entry_by_rule:
                    if not entry_by_rule[rule.id].approved:
                        step_complete = False
                    continue
                if rule.with_user(self.env.user).can_validate and not rule._has_exclusive_conflict(
                    res_id, self.env.uid, applicable
                ):
                    ent = entry_model.create(
                        {
                            "rule_id": rule.id,
                            "res_id": int(res_id),
                            "user_id": self.env.uid,
                            "approved": True,
                        }
                    )
                    ent._notify_approval()
                    rule._unlink_request(res_id)
                    entry_by_rule[rule.id] = ent
                else:
                    step_complete = False
            if not step_complete:
                break

        missing = [
            r for r in applicable if r.id not in entry_by_rule or not entry_by_rule[r.id].approved
        ]
        if not missing:
            return {"approved": True}

        # Schedule To-Do requests for earliest incomplete step
        self._escalate_next_step(res_id, applicable)
        msg = (
            _("One approval step is still required before continuing.")
            if len(missing) == 1
            else _("%s approval steps are still required before continuing.", len(missing))
        )
        return {
            "approved": False,
            "notification": {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "title": _("Approval Required"),
                    "message": msg,
                },
            },
        }

    def set_approval(self, res_id, approved):
        """Record an explicit Approve or Reject decision for this rule and record."""
        self.ensure_one()
        if self.model_name not in self.env:
            raise UserError(_("Target model '%s' is unavailable.", self.model_name))
        record = self.env[self.model_name].browse(int(res_id)).exists()
        if not record:
            raise UserError(_("Target record no longer exists."))
        record.check_access("write")
        if not self.with_user(self.env.user).can_validate and not self.env.su:
            raise AccessError(_("You are not authorized to validate this approval step."))

        siblings = self._matching_rules(
            self.model_name, method=self.method, action_id=self.action_id.id
        )
        self._lock_rules(siblings)
        if self._has_exclusive_conflict(res_id, self.env.uid, siblings):
            raise UserError(
                _(
                    "Exclusive Approval is enabled: the same person cannot validate more than "
                    "one step on this action."
                )
            )
        entry_model = self.env["studio.approval.entry"].sudo()
        existing = entry_model.search(
            [
                ("rule_id", "=", self.id),
                ("model", "=", self.model_name),
                ("res_id", "=", int(res_id)),
            ],
            limit=1,
        )
        if existing:
            raise UserError(_("A decision has already been recorded for this step."))
        entry = entry_model.create(
            {
                "rule_id": self.id,
                "res_id": int(res_id),
                "user_id": self.env.uid,
                "approved": bool(approved),
            }
        )
        entry._notify_approval()
        self._unlink_request(res_id)
        if approved:
            applicable = siblings.filtered(lambda r: r._rule_applies_to_record(record))
            self._escalate_next_step(res_id, applicable)
        return entry.id

    def delete_approval(self, res_id):
        """Revoke an approval/rejection decision if caller is author or higher-step validator."""
        self.ensure_one()
        entry_model = self.env["studio.approval.entry"].sudo()
        entry = entry_model.search(
            [
                ("rule_id", "=", self.id),
                ("model", "=", self.model_name),
                ("res_id", "=", int(res_id)),
            ],
            limit=1,
        )
        if not entry:
            return False
        can_revoke = self.env.is_system() or entry.user_id.id == self.env.uid
        if not can_revoke:
            siblings = self._matching_rules(
                self.model_name, method=self.method, action_id=self.action_id.id
            )
            my_order = int(self.notification_order or "1")
            higher = siblings.filtered(
                lambda r: (
                    int(r.notification_order or "1") > my_order
                    and r.with_user(self.env.user).can_validate
                )
            )
            can_revoke = bool(higher)
        if not can_revoke:
            raise AccessError(_("You are not allowed to revoke this approval decision."))
        entry.unlink()
        return True

    def open_delegate_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Delegate Approval"),
            "res_model": "studio.approval.rule.delegate",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_approval_rule_id": self.id},
        }

    @api.model
    def open_kanban_rules(self, model, method=False, action_id=False):
        dom = [("model_name", "=", model)]
        ctx = {}
        model_rec = self.env["ir.model"].sudo().search([("model", "=", model)], limit=1)
        if model_rec:
            ctx["default_model_id"] = model_rec.id
        if method:
            dom.append(("method", "=", method))
            ctx["default_method"] = method
        elif action_id:
            dom.append(("action_id", "=", int(action_id)))
            ctx["default_action_id"] = int(action_id)
        return {
            "type": "ir.actions.act_window",
            "name": _("Approval Rules"),
            "res_model": "studio.approval.rule",
            "view_mode": "kanban,list,form",
            "views": [(False, mode) for mode in ("kanban", "list", "form")],
            "domain": dom,
            "context": ctx,
        }


class StudioApprovalRuleApprover(models.Model):
    _name = "studio.approval.rule.approver"
    _description = "Studio Approval Rule Approver"
    _order = "id desc"

    user_id = fields.Many2one("res.users", string="User", required=True, ondelete="cascade")
    rule_id = fields.Many2one(
        "studio.approval.rule", string="Rule", required=True, ondelete="cascade", index=True
    )
    date_to = fields.Date(string="Valid Until")
    is_delegation = fields.Boolean(string="Delegated", default=True)


class StudioApprovalEntry(models.Model):
    _name = "studio.approval.entry"
    _description = "Studio Approval Entry"
    _order = "id desc"

    _uniq_combination = models.Constraint(
        "UNIQUE(rule_id, model, res_id)",
        "Only one decision per approval rule and record is allowed.",
    )
    _model_res_id_idx = models.Index("(model, res_id)")

    name = fields.Char(string="Entry", compute="_compute_name", store=True)
    user_id = fields.Many2one(
        "res.users",
        string="Validator",
        required=True,
        ondelete="restrict",
        index=True,
        default=lambda self: self.env.user,
    )
    rule_id = fields.Many2one(
        "studio.approval.rule",
        string="Approval Rule",
        required=True,
        ondelete="cascade",
        index=True,
    )
    model = fields.Char(string="Model", related="rule_id.model_name", store=True, readonly=True)
    method = fields.Char(string="Method", related="rule_id.method", store=True, readonly=True)
    action_id = fields.Many2one(
        "ir.actions.actions",
        string="Action",
        related="rule_id.action_id",
        store=True,
        readonly=True,
    )
    res_id = fields.Many2oneReference(
        string="Record ID",
        model_field="model",
        required=True,
    )
    reference = fields.Char(string="Reference", compute="_compute_reference")
    approved = fields.Boolean(string="Approved", default=False)
    record_display_name = fields.Char(
        string="Record",
        compute="_compute_record_display_name",
    )
    state = fields.Selection(
        [("approved", "Approved"), ("rejected", "Rejected")],
        string="Status",
        compute="_compute_state",
    )

    @api.depends("rule_id.message", "rule_id.name", "model", "res_id")
    def _compute_name(self):
        for ent in self:
            label = ent.rule_id.message or ent.rule_id.name or _("Approval")
            ent.name = f"{ent.record_display_name or ent.model} - {label}"

    @api.depends("model", "res_id")
    def _compute_reference(self):
        for ent in self:
            ent.reference = f"{ent.model},{ent.res_id}" if ent.model and ent.res_id else ""

    @api.depends("model", "res_id")
    def _compute_record_display_name(self):
        for ent in self:
            if ent.model and ent.res_id and ent.model in self.env:
                rec = self.env[ent.model].sudo().browse(ent.res_id).exists()
                ent.record_display_name = rec.display_name if rec else f"{ent.model}#{ent.res_id}"
            else:
                ent.record_display_name = ""

    @api.depends("approved")
    def _compute_state(self):
        for ent in self:
            ent.state = "approved" if ent.approved else "rejected"

    def write(self, vals):
        raise AccessError(_("Approval entries are immutable audit records and cannot be edited."))

    def action_show_model(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self.model,
            "res_id": self.res_id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    @api.model
    def _delete_entries(self, records):
        if not records:
            return
        self.sudo().search([("model", "=", records._name), ("res_id", "in", records.ids)]).unlink()

    def _notify_approval(self):
        for ent in self.sudo():
            if not ent.model or ent.model not in self.env:
                continue
            target = self.env[ent.model].sudo().browse(ent.res_id).exists()
            if not target or not hasattr(target, "message_post_with_source"):
                continue
            partner_ids = ent.rule_id.users_to_notify.mapped("partner_id").ids
            target.message_post_with_source(
                "web_studio.notify_approval",
                render_values={
                    "entry": ent,
                    "approved": ent.approved,
                    "rule": ent.rule_id,
                    "user": ent.user_id,
                },
                partner_ids=partner_ids,
                subtype_xmlid="mail.mt_note",
            )


class StudioApprovalRequest(models.Model):
    _name = "studio.approval.request"
    _description = "Studio Approval Request"

    mail_activity_id = fields.Many2one(
        "mail.activity",
        string="Activity",
        required=True,
        ondelete="cascade",
        index=True,
    )
    rule_id = fields.Many2one(
        "studio.approval.rule",
        string="Approval Rule",
        required=True,
        ondelete="cascade",
        index=True,
    )
    res_id = fields.Many2oneReference(
        string="Record ID",
        model_field="model",
        required=True,
    )
    model = fields.Char(
        string="Model",
        related="mail_activity_id.res_model",
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        reqs = super().create(vals_list)
        for req in reqs:
            if req.mail_activity_id:
                req.mail_activity_id.sudo().write({"studio_approval_request_id": req.id})
        return reqs


class MailActivityStudioApproval(models.Model):
    _inherit = "mail.activity"

    studio_approval_request_id = fields.Many2one(
        "studio.approval.request",
        string="Approval Request",
        ondelete="cascade",
        index=True,
    )

    def _action_done(self, feedback=False, attachment_ids=None):
        approval_reqs = (
            self.sudo().mapped("studio_approval_request_id").exists()
            if not self.env.context.get("_from_approval_cleanup")
            else self.env["studio.approval.request"]
        )
        res = super()._action_done(feedback=feedback, attachment_ids=attachment_ids)
        for req in approval_reqs:
            rule = req.rule_id
            rec_id = req.res_id
            if not rule.exists():
                continue
            entry_exists = (
                self.env["studio.approval.entry"]
                .sudo()
                .search_count(
                    [
                        ("rule_id", "=", rule.id),
                        ("model", "=", rule.model_name),
                        ("res_id", "=", rec_id),
                    ]
                )
            )
            if not entry_exists:
                try:
                    rule.with_user(self.env.user).set_approval(rec_id, True)
                except Exception as err:
                    _logger.warning("Could not auto-approve on activity completion: %s", err)
        return res


class StudioApprovalRuleDelegate(models.TransientModel):
    _name = "studio.approval.rule.delegate"
    _description = "Delegate Approval Rule"

    approval_rule_id = fields.Many2one(
        "studio.approval.rule",
        string="Approval Rule",
        required=True,
        ondelete="cascade",
    )
    approver_ids = fields.Many2many(
        "res.users",
        string="Delegate To",
        domain="[('share', '=', False), ('id', '!=', 1), ('id', '!=', uid)]",
    )
    users_to_notify = fields.Many2many(
        "res.users",
        relation="res_user_approval_rule_notify_rel",
        column1="wizard_id",
        column2="user_id",
        string="Users to Notify",
        domain="[('share', '=', False), ('id', '!=', 1)]",
    )
    date_to = fields.Date(string="Valid Until")

    def action_delegate(self):
        self.ensure_one()
        rule = self.approval_rule_id
        if not self.env.su and not rule.with_user(self.env.user).can_validate:
            raise AccessError(_("Only an active validator of this rule can delegate approval."))
        log_model = self.env["studio.approval.rule.approver"].sudo()
        for delegate_user in self.approver_ids:
            log_model.create(
                {
                    "rule_id": rule.id,
                    "user_id": delegate_user.id,
                    "date_to": self.date_to or False,
                    "is_delegation": True,
                }
            )
        if self.users_to_notify:
            rule.sudo().write({"users_to_notify": [(4, u.id) for u in self.users_to_notify]})
        return {"type": "ir.actions.act_window_close"}
