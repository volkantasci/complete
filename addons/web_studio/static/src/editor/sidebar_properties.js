// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    Component,
    onMounted,
    onPatched,
    onWillStart,
    onWillUpdateProps,
    proxy,
    signal,
    t,
    usePlugin,
    useProps,
} from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import { fieldBadgeForType } from "@web_studio/client_action/studio_icons";
import { SelectionValuesDialog } from "@web_studio/dialogs/field_config_dialogs";
import {
    getFieldLabel as fieldLabelAccessor,
    shouldShowTrackingOption,
} from "@web_studio/editor/studio_helpers";

const WIDGETS_BY_TYPE = {
    char: [
        { value: "email", label: "Email (email)" },
        { value: "phone", label: "Phone (phone)" },
        { value: "url", label: "URL (url)" },
        { value: "badge", label: "Badge (badge)" },
        { value: "CopyClipboardChar", label: "Copy to Clipboard" },
    ],
    date: [
        { value: "date", label: "Date (date)" },
        { value: "remaining_days", label: "Remaining Days" },
        { value: "daterange", label: "Date Range" },
    ],
    datetime: [
        { value: "datetime", label: "Date & Time (datetime)" },
        { value: "date", label: "Date (date)" },
        { value: "remaining_days", label: "Remaining Days" },
    ],
    float: [
        { value: "float_time", label: "Time (float_time)" },
        { value: "percentage", label: "Percentage" },
        { value: "progressbar", label: "Progress Bar" },
    ],
    monetary: [{ value: "monetary", label: "Monetary (monetary)" }],
    selection: [
        { value: "badge", label: "Badge (badge)" },
        { value: "radio", label: "Radio (radio)" },
        { value: "priority", label: "Priority (priority)" },
        { value: "statusbar", label: "Statusbar (statusbar)" },
    ],
    many2one: [
        { value: "many2one_avatar_user", label: "User Avatar" },
        { value: "many2one_avatar", label: "Avatar" },
        { value: "badge", label: "Badge" },
    ],
    many2many: [
        { value: "many2many_tags", label: "Tags (many2many_tags)" },
        { value: "many2many_checkboxes", label: "Checkboxes" },
    ],
    binary: [
        { value: "image", label: "Image (image)" },
        { value: "signature", label: "Signature (signature)" },
        { value: "pdf_viewer", label: "PDF Viewer" },
    ],
    boolean: [{ value: "boolean_toggle", label: "Toggle Switch" }],
};

export class SidebarProperties extends Component {
    static template = "web_studio.SidebarProperties";

    props = useProps({
        resModel: t.string(),
        viewType: t.string(),
        selectedNode: t.any().optional(),
        modelFields: t.object(),
        studioViewId: t.any().optional(),
        studioViewArch: t.any().optional(),
        onApplyOperation: t.function(),
        onReloadView: t.function(),
    });

    debugMode = usePlugin(DebugModePlugin);

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.action = useService("action");
        this.approvalSvc = useService("studio_approval");
        this.notification = useService("notification");

        this.approvalOrders = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];
        this.rootRef = signal(null);
        this.state = proxy({
            defaultValue: "",
            tracking: false,
            manual: false,
            approvalRules: [],
            internalUsers: [],
            allGroups: [],
        });

        const syncIndeterminate = () => {
            const root = this.rootRef();
            if (!root) {
                return;
            }
            for (const cb of root.querySelectorAll("input[type='checkbox']")) {
                cb.indeterminate = cb.dataset.indeterminate === "1";
            }
        };

        onWillStart(async () => {
            await this._loadNodeContext(this.props.selectedNode);
        });
        onWillUpdateProps(async (nextProps) => {
            if (nextProps.selectedNode !== this.props.selectedNode) {
                await this._loadNodeContext(nextProps.selectedNode);
            }
        });
        onMounted(syncIndeterminate);
        onPatched(syncIndeterminate);
    }

    get isDebug() {
        return this.debugMode.isActive();
    }

    get attrs() {
        return (this.props.selectedNode && this.props.selectedNode.attrs) || {};
    }

    get isFieldNode() {
        return Boolean(this.props.selectedNode && this.props.selectedNode.tag === "field");
    }

    get isButtonNode() {
        return Boolean(this.props.selectedNode && this.props.selectedNode.tag === "button");
    }

    get fieldMeta() {
        const fname = this.attrs.name;
        return (fname && this.props.modelFields && this.props.modelFields[fname]) || {};
    }

    get nodeHeaderTitle() {
        if (this.isFieldNode) {
            return "Field";
        }
        if (this.isButtonNode) {
            return "Button";
        }
        const tag = (this.props.selectedNode && this.props.selectedNode.tag) || "Element";
        return tag.charAt(0).toUpperCase() + tag.slice(1);
    }

    get nodeTypeBadge() {
        if (this.isFieldNode) {
            return fieldBadgeForType(this.fieldMeta.type);
        }
        if (this.isButtonNode) {
            return "▣";
        }
        return "◇";
    }

    get widgetChoices() {
        return WIDGETS_BY_TYPE[this.fieldMeta.type] || [];
    }

    get isNumericField() {
        return ["integer", "float", "monetary"].includes(this.fieldMeta.type);
    }

    get fieldLabel() {
        return fieldLabelAccessor.call(this);
    }

    /**
     * The "Track in chatter" option is offered for manual fields except one-to-many, binary
     * and image fields; a manual HTML field offers it only when it is already tracked.
     */
    get showTrackingOption() {
        return shouldShowTrackingOption({
            manual: this.state.manual,
            ttype: this.fieldMeta.type,
            tracked: this.state.tracking,
        });
    }

    get currentAggregate() {
        if (this.attrs.sum) {
            return "sum";
        }
        if (this.attrs.avg) {
            return "avg";
        }
        return "";
    }

    modifierState(name) {
        let raw = this.attrs[name];
        // In the list view the Invisible state is carried by column_invisible.
        if (name === "invisible" && this.props.viewType === "list") {
            raw = this.attrs.column_invisible || this.attrs.invisible;
        }
        if (!raw || raw === "0" || raw === "False" || raw === "false") {
            return "false";
        }
        if (raw === "1" || raw === "True" || raw === "true") {
            return "true";
        }
        return "cond";
    }

    async _loadNodeContext(node) {
        if (!node) {
            return;
        }
        if (node.tag === "field" && node.attrs && node.attrs.name) {
            try {
                const info = await rpc("/web_studio/get_field_infos", {
                    model_name: this.props.resModel,
                    field_name: node.attrs.name,
                });
                this.state.defaultValue =
                    info &&
                    info.default_value !== false &&
                    info.default_value !== null &&
                    info.default_value !== undefined
                        ? String(info.default_value)
                        : "";
                this.state.tracking = Boolean(info && info.tracking);
                this.state.manual = Boolean(info && info.manual);
            } catch {
                this.state.defaultValue = "";
                this.state.tracking = false;
                this.state.manual = false;
            }
        } else if (node.tag === "button" && this.props.viewType === "form") {
            await this._loadButtonApprovals(node);
        }
    }

    async _loadButtonApprovals(node) {
        const btype = node.attrs && node.attrs.type;
        const bname = node.attrs && node.attrs.name;
        if (!bname || (btype !== "object" && btype !== "action")) {
            this.state.approvalRules = [];
            return;
        }
        if (!this.state.internalUsers.length) {
            this.state.internalUsers = await this.orm.searchRead(
                "res.users",
                [
                    ["share", "=", false],
                    ["id", "!=", 1],
                ],
                ["id", "name"],
                { order: "name asc", limit: 100 }
            );
        }
        if (!this.state.allGroups.length) {
            this.state.allGroups = await this.orm.searchRead(
                "res.groups",
                [],
                ["id", "display_name"],
                { order: "name asc", limit: 150 }
            );
        }
        const spec = await this.approvalSvc.getSpec(
            this.props.resModel,
            btype === "object" ? bname : false,
            btype === "action" ? bname : false,
            false,
            true
        );
        this.state.approvalRules = (spec.items || []).map((it) => it.rule);
    }

    updateAttr(attrName, value) {
        const node = this.props.selectedNode;
        if (!node) {
            return;
        }
        const patch = { [attrName]: value };
        // Item 2: in a list view the Invisible checkbox must toggle the column
        // visibility attribute (column_invisible) as well, and clear both on untick.
        if (attrName === "invisible" && this.props.viewType === "list") {
            patch.column_invisible = value === "1" ? "1" : "0";
        }
        if (attrName === "readonly" && value === "1" && this.props.viewType === "form") {
            patch.force_save = "1";
        }
        this.props.onApplyOperation({
            type: "attributes",
            target: {
                tag: node.tag,
                attrs: node.attrs,
                xpath_info: node.xpath,
            },
            new_attrs: patch,
        });
    }

    onToggleModifier(modName, checked) {
        this.updateAttr(modName, checked ? "1" : "0");
    }

    onEditConditional(modName) {
        const cur = this.attrs[modName];
        const domainStr =
            cur && cur !== "0" && cur !== "1" && cur.startsWith("[") ? cur : "[]";
        this.dialog.add(DomainSelectorDialog, {
            resModel: this.props.resModel,
            domain: domainStr,
            isDebugMode: this.isDebug,
            onConfirm: (nextDom) => {
                this.updateAttr(modName, nextDom === "[]" ? "0" : nextDom);
            },
        });
    }

    async onLabelChange(ev) {
        const val = ev.target.value.trim();
        this.updateAttr("string", val);
        if (this.state.manual && this.attrs.name && val) {
            await rpc("/web_studio/edit_field", {
                model_name: this.props.resModel,
                field_name: this.attrs.name,
                values: { field_description: val },
            });
        }
    }

    onAggregateChange(ev) {
        const val = ev.target.value;
        const label = this.attrs.string || this.fieldMeta.string || "Total";
        const node = this.props.selectedNode;
        this.props.onApplyOperation({
            type: "attributes",
            target: { tag: node.tag, attrs: node.attrs, xpath_info: node.xpath },
            new_attrs: {
                sum: val === "sum" ? label : "",
                avg: val === "avg" ? label : "",
            },
        });
    }

    async onDefaultValueChange(ev) {
        const val = ev.target.value;
        this.state.defaultValue = val;
        if (this.attrs.name) {
            await rpc("/web_studio/set_default_value", {
                model_name: this.props.resModel,
                field_name: this.attrs.name,
                value: val || false,
            });
        }
    }

    async onTrackingChange(checked) {
        this.state.tracking = checked;
        if (this.attrs.name) {
            await rpc("/web_studio/set_field_tracking", {
                model_name: this.props.resModel,
                field_name: this.attrs.name,
                tracking: checked,
            });
        }
    }

    async onRenameField(ev) {
        const nextName = ev.target.value.trim();
        if (!nextName || nextName === this.attrs.name) {
            return;
        }
        await rpc("/web_studio/rename_field", {
            studio_view_id: this.props.studioViewId,
            studio_view_arch: this.props.studioViewArch,
            model: this.props.resModel,
            old_name: this.attrs.name,
            new_name: nextName,
        });
        await this.props.onReloadView();
    }

    onEditSelectionValues() {
        const curSel = this.fieldMeta.selection || [];
        this.dialog.add(SelectionValuesDialog, {
            initialValues: curSel,
            onConfirm: async (nextSel) => {
                const res = await rpc("/web_studio/edit_field", {
                    model_name: this.props.resModel,
                    field_name: this.attrs.name,
                    values: { selection: nextSel },
                    force_edit: false,
                });
                if (res && res.records_linked) {
                    this.dialog.add(ConfirmationDialog, {
                        title: _t("Confirm Selection Update"),
                        body: res.message,
                        confirmLabel: _t("Update Anyway"),
                        confirm: async () => {
                            await rpc("/web_studio/edit_field", {
                                model_name: this.props.resModel,
                                field_name: this.attrs.name,
                                values: { selection: nextSel },
                                force_edit: true,
                            });
                            await this.props.onReloadView();
                        },
                        cancel: () => {},
                    });
                } else {
                    await this.props.onReloadView();
                }
            },
        });
    }

    async onOpenFieldMore() {
        const found = await this.orm.searchRead(
            "ir.model.fields",
            [
                ["model", "=", this.props.resModel],
                ["name", "=", this.attrs.name],
            ],
            ["id"],
            { limit: 1 }
        );
        if (found && found[0]) {
            await this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "ir.model.fields",
                res_id: found[0].id,
                views: [[false, "form"]],
                target: "new",
            });
        }
    }

    // ---- Approval Rules authoring inside Button Properties (S13) ----

    async _mutateApproval(operations) {
        const node = this.props.selectedNode;
        const btype = node.attrs.type;
        const bname = node.attrs.name;
        await rpc("/web_studio/edit_approval", {
            model: this.props.resModel,
            method: btype === "object" ? bname : false,
            action: btype === "action" ? Number(bname) : false,
            operations,
        });
        this.approvalSvc.invalidate(this.props.resModel);
        await this._loadButtonApprovals(node);
    }

    async onAddApprovalStep() {
        const nextOrder = String(Math.min(9, this.state.approvalRules.length + 1));
        await this._mutateApproval([{ type: "create", notification_order: nextOrder }]);
    }

    async onDeleteApprovalRule(rule) {
        await this._mutateApproval([{ type: "archive", rule_id: rule.id }]);
    }

    async updateRuleField(rule, key, value) {
        await this._mutateApproval([
            { type: "update", rule_id: rule.id, values: { [key]: value } },
        ]);
    }

    async addApprover(rule, ev) {
        const uid = Number(ev.target.value);
        ev.target.value = "";
        if (!uid) {
            return;
        }
        const ids = Array.from(new Set([...(rule.approver_ids || []).map((u) => u.id), uid]));
        await this.updateRuleField(rule, "approver_ids", ids);
    }

    async removeApprover(rule, uid) {
        const ids = (rule.approver_ids || []).map((u) => u.id).filter((id) => id !== uid);
        await this.updateRuleField(rule, "approver_ids", ids);
    }

    async addNotifyUser(rule, ev) {
        const uid = Number(ev.target.value);
        ev.target.value = "";
        if (!uid) {
            return;
        }
        const ids = Array.from(new Set([...(rule.users_to_notify || []).map((u) => u.id), uid]));
        await this.updateRuleField(rule, "users_to_notify", ids);
    }

    async removeNotifyUser(rule, uid) {
        const ids = (rule.users_to_notify || []).map((u) => u.id).filter((id) => id !== uid);
        await this.updateRuleField(rule, "users_to_notify", ids);
    }

    onEditRuleDomain(rule) {
        this.dialog.add(DomainSelectorDialog, {
            resModel: this.props.resModel,
            domain: rule.domain || "[]",
            isDebugMode: this.isDebug,
            onConfirm: async (nextDom) => {
                await this.updateRuleField(rule, "domain", nextDom === "[]" ? false : nextDom);
            },
        });
    }

    async onOpenApprovalKanban() {
        const node = this.props.selectedNode;
        await this.approvalSvc.openKanban(
            this.props.resModel,
            node.attrs.type === "object" ? node.attrs.name : false,
            node.attrs.type === "action" ? node.attrs.name : false
        );
    }

    onRemoveNode() {
        const node = this.props.selectedNode;
        if (!node) {
            return;
        }
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove from View"),
            body: _t("Remove this element from the current view layout?"),
            confirmLabel: _t("Remove"),
            confirm: () => {
                this.props.onApplyOperation({
                    type: "remove",
                    target: {
                        tag: node.tag,
                        attrs: node.attrs,
                        xpath_info: node.xpath,
                    },
                });
            },
            cancel: () => {},
        });
    }
}
