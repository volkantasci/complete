// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { cookie } from "@web/core/browser/cookie";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";

const NON_EDITABLE_MODELS = new Set([
    "res.config.settings",
    "board.board",
    "knowledge.article",
    "marketing.campaign",
    "account.bank.statement.line",
]);

const NON_EDITABLE_ACTION_XMLIDS = new Set([
    "base.action_res_users_my",
    "base.action_res_config_settings",
]);

function isColorSchemeDark() {
    return (
        cookie.get("color_scheme") === "dark" ||
        document.documentElement.classList.contains("o_dark") ||
        document.body.classList.contains("o_dark")
    );
}

export function isActionEditableInStudio(action) {
    if (!action) {
        return false;
    }
    if (action.type === "ir.actions.client") {
        return action.tag === "menu";
    }
    if (action.type !== "ir.actions.act_window") {
        return false;
    }
    if (action.xml_id && NON_EDITABLE_ACTION_XMLIDS.has(action.xml_id)) {
        return false;
    }
    if (!action.res_model) {
        return false;
    }
    if (NON_EDITABLE_MODELS.has(action.res_model) && !action.res_model.startsWith("x_")) {
        return false;
    }
    const views = action.views || [];
    if (views.length && views.every((pair) => pair[1] === "qweb")) {
        return false;
    }
    return true;
}

export const studioRuntimeService = {
    dependencies: ["action", "menu", "notification", "orm"],
    start(env, { action, menu, notification, orm }) {
        const state = proxy({
            mode: null, // null | "home_menu" | "editor" | "app_creator"
            loading: false,
            ready: false,
            editedAction: null,
            editedViewType: null,
            editedViewId: null,
            editedResId: null,
            editedReport: null,
            editorTab: "views",
            previousController: null,
            bundleLoaded: false,
        });

        async function ensureBundleLoaded() {
            const bundleName = isColorSchemeDark()
                ? "web_studio.studio_assets_dark"
                : "web_studio.studio_assets";
            await loadBundle(bundleName);
            state.bundleLoaded = true;
        }

        function currentController() {
            return action.currentController || null;
        }

        function isCurrentActionEditable() {
            const ctrl = currentController();
            if (!ctrl || !ctrl.action) {
                return true;
            }
            if (ctrl.action.tag === "studio") {
                return true;
            }
            return isActionEditableInStudio(ctrl.action);
        }

        async function resolveWindowAction(actionIdOrObj) {
            if (!actionIdOrObj) {
                return null;
            }
            if (typeof actionIdOrObj === "object" && actionIdOrObj.res_model) {
                return actionIdOrObj;
            }
            const loaded = await action.loadAction(actionIdOrObj);
            return loaded || null;
        }

        async function open(requestedMode = null, actionSpec = null, opts = {}) {
            if (!user.isSystem) {
                notification.add(_t("Only System Administrators can open Studio."), {
                    type: "warning",
                });
                return;
            }
            state.loading = true;
            try {
                await ensureBundleLoaded();
                const ctrl = currentController();
                if (!state.mode && ctrl && ctrl.action && ctrl.action.tag !== "studio") {
                    state.previousController = {
                        action: ctrl.action,
                        viewType: ctrl.view?.type || null,
                        resId: ctrl.props?.resId || null,
                    };
                }

                let targetMode = requestedMode;
                let targetAction = actionSpec ? await resolveWindowAction(actionSpec) : null;
                let targetViewType = opts.viewType || null;
                let targetResId = opts.resId || null;

                if (!targetMode) {
                    if (targetAction && targetAction.type === "ir.actions.act_window") {
                        targetMode = "editor";
                    } else if (
                        ctrl &&
                        ctrl.action &&
                        ctrl.action.type === "ir.actions.act_window"
                    ) {
                        if (!isActionEditableInStudio(ctrl.action)) {
                            notification.add(
                                _t("This view cannot be customized in Studio."),
                                { type: "danger" }
                            );
                            return;
                        }
                        targetMode = "editor";
                        targetAction = ctrl.action;
                        targetViewType = targetViewType || ctrl.view?.type || null;
                        targetResId =
                            targetResId ||
                            ctrl.props?.resId ||
                            (ctrl.props?.state && ctrl.props.state.resId) ||
                            null;
                    } else {
                        targetMode = "home_menu";
                    }
                }

                if (targetMode === "editor" && targetAction) {
                    if (!isActionEditableInStudio(targetAction)) {
                        notification.add(
                            _t("This screen cannot be customized in Studio."),
                            { type: "danger" }
                        );
                        return;
                    }
                    state.editedAction = targetAction;
                    const firstViewType =
                        (targetAction.views && targetAction.views[0] && targetAction.views[0][1]) ||
                        (targetAction.view_mode && targetAction.view_mode.split(",")[0]) ||
                        "list";
                    state.editedViewType =
                        opts.openViewsOverview ? null : targetViewType || firstViewType;
                    state.editedResId = targetResId;
                    state.editorTab = opts.editorTab || "views";
                    state.editedReport = opts.report || null;
                } else if (targetMode === "home_menu") {
                    state.editedReport = null;
                }

                state.mode = targetMode;
                state.ready = true;
                env.bus.trigger("STUDIO:MODE-CHANGED", { mode: state.mode });

                const nowCtrl = currentController();
                if (!nowCtrl || nowCtrl.action?.tag !== "studio") {
                    await action.doAction(
                        {
                            type: "ir.actions.client",
                            tag: "studio",
                            target: "fullscreen",
                            params: { mode: state.mode },
                        },
                        { clearBreadcrumbs: false }
                    );
                }
            } finally {
                state.loading = false;
            }
        }

        async function openMenuAction(menuItem) {
            if (!menuItem || !menuItem.actionID) {
                return;
            }
            const loaded = await resolveWindowAction(menuItem.actionID);
            if (!loaded || !isActionEditableInStudio(loaded)) {
                notification.add(
                    _t("The selected menu cannot be customized in Studio."),
                    { type: "danger" }
                );
                return;
            }
            menu.setCurrentMenu(menuItem);
            await open("editor", loaded, { editorTab: "views" });
        }

        async function openHomeMenu() {
            state.mode = "home_menu";
            state.editedReport = null;
            env.bus.trigger("STUDIO:MODE-CHANGED", { mode: "home_menu" });
        }

        async function openAppCreator() {
            await ensureBundleLoaded();
            state.mode = "app_creator";
            env.bus.trigger("STUDIO:MODE-CHANGED", { mode: "app_creator" });
            const nowCtrl = currentController();
            if (!nowCtrl || nowCtrl.action?.tag !== "studio") {
                await action.doAction({
                    type: "ir.actions.client",
                    tag: "studio",
                    target: "fullscreen",
                    params: { mode: "app_creator" },
                });
            }
        }

        async function reloadEditedAction(opts = {}) {
            if (!state.editedAction) {
                return null;
            }
            env.bus.trigger("CLEAR-CACHES");
            const actionId = state.editedAction.id;
            if (actionId) {
                const fresh = await action.loadAction(actionId);
                if (fresh) {
                    state.editedAction = fresh;
                }
            }
            if (opts.viewType !== undefined) {
                state.editedViewType = opts.viewType;
            }
            env.bus.trigger("STUDIO:ACTION-RELOADED");
            return state.editedAction;
        }

        async function leave(customAction = null) {
            const lastAction = state.editedAction;
            const lastViewType = state.editedViewType;
            const lastResId = state.editedResId;
            const prevCtrl = state.previousController;

            state.mode = null;
            state.ready = false;
            state.editedAction = null;
            state.editedViewType = null;
            state.editedResId = null;
            state.editedReport = null;
            state.previousController = null;
            env.bus.trigger("CLEAR-CACHES");
            env.bus.trigger("STUDIO:MODE-CHANGED", { mode: null });

            await menu.reload();

            if (customAction) {
                await action.doAction(customAction, { clearBreadcrumbs: true });
                return;
            }
            if (lastAction && lastAction.id) {
                const opts = { clearBreadcrumbs: true };
                if (lastViewType && lastViewType !== "search") {
                    opts.viewType = lastViewType;
                }
                if (lastResId && lastViewType === "form") {
                    opts.props = { resId: lastResId };
                }
                await action.doAction(lastAction.id, opts);
                return;
            }
            if (prevCtrl && prevCtrl.action && prevCtrl.action.tag !== "studio") {
                await action.doAction(prevCtrl.action, { clearBreadcrumbs: true });
                return;
            }
            await action.doAction("menu", { clearBreadcrumbs: true });
        }

        async function toggle() {
            if (state.mode) {
                await leave();
            } else {
                await open();
            }
        }

        return {
            state,
            get mode() {
                return state.mode;
            },
            get loading() {
                return state.loading;
            },
            get ready() {
                return state.ready;
            },
            get editedAction() {
                return state.editedAction;
            },
            get editedViewType() {
                return state.editedViewType;
            },
            set editedViewType(v) {
                state.editedViewType = v;
            },
            get editedResId() {
                return state.editedResId;
            },
            set editedResId(v) {
                state.editedResId = v;
            },
            get editorTab() {
                return state.editorTab;
            },
            set editorTab(v) {
                state.editorTab = v;
            },
            get editedReport() {
                return state.editedReport;
            },
            set editedReport(v) {
                state.editedReport = v;
            },
            isActionEditable: isActionEditableInStudio,
            isCurrentActionEditable,
            ensureBundleLoaded,
            open,
            openMenuAction,
            openHomeMenu,
            openAppCreator,
            reloadEditedAction,
            leave,
            toggle,
            rpc,
            orm,
        };
    },
};

registry.category("services").add("studio", studioRuntimeService);
registry.category("web_studio.editor_tabs");
registry.category("studio_navbar_menubuttons");
