// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, usePlugin, useProps } from "@odoo/owl";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import { VIEW_TYPE_META } from "@web_studio/client_action/studio_icons";
import { ViewActivateConfigDialog } from "@web_studio/dialogs/field_config_dialogs";

const OVERVIEW_SECTIONS = [
    { id: "general", title: "General views", types: ["form", "search", "activity"] },
    { id: "multiple", title: "Multiple records views", types: ["list", "kanban", "map"] },
    { id: "timeline", title: "Timeline views", types: ["calendar", "gantt"] },
    { id: "reporting", title: "Reporting views", types: ["graph", "pivot", "cohort"] },
];

export class ViewsOverview extends Component {
    static template = "web_studio.ViewsOverview";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        editedAction: t.object(),
        onOpenView: t.function(),
        onActionChanged: t.function(),
    });

    debugMode = usePlugin(DebugModePlugin);

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");

        this.state = proxy({
            actionTitle: this.props.editedAction.name || "",
            actionHelp: this.props.editedAction.help || "",
            selectedGroups: [],
            allGroups: [],
        });

        onWillStart(async () => {
            const groups = await this.orm.searchRead(
                "res.groups",
                [],
                ["id", "display_name"],
                { order: "name asc", limit: 200 }
            );
            this.state.allGroups = groups || [];
            const rawIds =
                this.props.editedAction.group_ids || this.props.editedAction.groups_id || [];
            this.state.selectedGroups = (groups || [])
                .filter((g) => rawIds.includes(g.id))
                .map((g) => ({ id: g.id, name: g.display_name }));
        });
    }

    get isDebug() {
        return this.debugMode.isActive();
    }

    get activeModes() {
        const raw = this.props.editedAction.view_mode || "";
        const modes = raw
            .split(",")
            .map((m) => m.trim())
            .filter(Boolean);
        return modes.length ? modes : ["list", "form"];
    }

    get defaultMode() {
        return this.activeModes[0] || "list";
    }

    get sections() {
        const activeSet = new Set([...this.activeModes, "search"]);
        return OVERVIEW_SECTIONS.map((sec) => {
            const cards = sec.types.map((vtype) => ({
                type: vtype,
                ...VIEW_TYPE_META[vtype],
                active: activeSet.has(vtype),
                isDefault: vtype === this.defaultMode,
            }));
            // Sort default -> active -> inactive
            cards.sort((a, b) => {
                const score = (c) => (c.isDefault ? 0 : c.active ? 1 : 2);
                return score(a) - score(b);
            });
            return { ...sec, cards };
        });
    }

    async onTitleChange(ev) {
        const val = ev.target.value.trim();
        this.state.actionTitle = val;
        if (this.props.editedAction.id && val) {
            await rpc("/web_studio/edit_action", {
                action_id: this.props.editedAction.id,
                args: { name: val },
            });
            await this.props.onActionChanged();
        }
    }

    async onHelpChange(ev) {
        const val = ev.target.value;
        this.state.actionHelp = val;
        if (this.props.editedAction.id) {
            await rpc("/web_studio/edit_action", {
                action_id: this.props.editedAction.id,
                args: { help: val },
            });
            await this.props.onActionChanged();
        }
    }

    async onAddGroup(ev) {
        const gid = Number(ev.target.value);
        ev.target.value = "";
        if (!gid || this.state.selectedGroups.some((g) => g.id === gid)) {
            return;
        }
        const found = this.state.allGroups.find((g) => g.id === gid);
        if (found) {
            this.state.selectedGroups.push({ id: found.id, name: found.display_name });
            await this._saveGroups();
        }
    }

    async removeGroup(gid) {
        this.state.selectedGroups = this.state.selectedGroups.filter((g) => g.id !== gid);
        await this._saveGroups();
    }

    async _saveGroups() {
        if (!this.props.editedAction.id) {
            return;
        }
        await rpc("/web_studio/edit_action", {
            action_id: this.props.editedAction.id,
            args: { group_ids: this.state.selectedGroups.map((g) => g.id) },
        });
        await this.props.onActionChanged();
    }

    async onOpenActionMore() {
        if (!this.props.editedAction.id) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "ir.actions.act_window",
            res_id: this.props.editedAction.id,
            views: [[false, "form"]],
            target: "new",
        });
    }

    async onCardClick(card) {
        if (card.active) {
            await this.props.onOpenView(card.type);
            return;
        }
        const res = await rpc("/web_studio/add_view_type", {
            action_id: this.props.editedAction.id,
            res_model: this.props.editedAction.res_model,
            view_type: card.type,
        });
        if (res && res.needs_config) {
            this.dialog.add(ViewActivateConfigDialog, {
                resModel: this.props.editedAction.res_model,
                viewType: card.type,
                onConfirm: async (attrs) => {
                    await rpc("/web_studio/create_default_view", {
                        model: this.props.editedAction.res_model,
                        view_type: card.type,
                        attrs,
                    });
                    await rpc("/web_studio/add_view_type", {
                        action_id: this.props.editedAction.id,
                        res_model: this.props.editedAction.res_model,
                        view_type: card.type,
                    });
                    await this.props.onActionChanged();
                    await this.props.onOpenView(card.type);
                },
            });
            return;
        }
        await this.props.onActionChanged();
        await this.props.onOpenView(card.type);
    }

    async onSetDefault(viewType) {
        const rest = this.activeModes.filter((m) => m !== viewType);
        const nextModes = [viewType, ...rest];
        await rpc("/web_studio/edit_action", {
            action_id: this.props.editedAction.id,
            args: { view_mode: nextModes.join(",") },
        });
        await this.props.onActionChanged();
    }

    async onDisableView(viewType) {
        const remaining = this.activeModes.filter((m) => m !== viewType);
        if (!remaining.length) {
            this.notification.add(
                _t("At least one view must stay active on this action."),
                { type: "warning" }
            );
            return;
        }
        await rpc("/web_studio/edit_action", {
            action_id: this.props.editedAction.id,
            args: { view_mode: remaining.join(",") },
        });
        await this.props.onActionChanged();
    }

    async onRestoreDefault(viewType) {
        const info = await rpc("/web_studio/get_studio_view_arch", {
            model: this.props.editedAction.res_model,
            view_type: viewType,
        });
        if (info && info.main_view_id) {
            await rpc("/web_studio/restore_default_view", { view_id: info.main_view_id });
            this.notification.add(_t("Default %s view restored.", viewType), { type: "success" });
        }
    }
}
