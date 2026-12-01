// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import {
    getEmbeddedProps,
    StateChangeManager,
    useEmbeddedState,
} from "@html_editor/others/embedded_component_utils";
import { Component, onError, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { View } from "@web/views/view";

export class EmbeddedViewComponent extends Component {
    static template = "knowledge.EmbeddedView";
    static components = { View, Dropdown, DropdownItem };

    props = useProps({
        host: t.object(),
        viewProps: t.object().optional({}),
        readonly: t.boolean().optional(false),
    });

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.embeddedState =
            !this.props.readonly && this.props.host && this.env.getStateChangeManager
                ? useEmbeddedState(this.props.host)
                : proxy({ viewProps: this.props.viewProps });
        this.state = proxy({
            ready: false,
            error: false,
            resolvedViewProps: null,
            editingTitle: false,
            titleDraft: "",
        });

        onError(() => {
            this.state.error = true;
        });

        onWillStart(() => this.prepareView());
    }

    get rawViewProps() {
        return this.embeddedState.viewProps || this.props.viewProps || {};
    }

    get displayTitle() {
        return this.rawViewProps.displayName || _t("Embedded View");
    }

    async prepareView() {
        const vp = this.rawViewProps;
        const activeArticleId =
            this.env.knowledgeArticleId ||
            this.env.editorShared?.getRecordInfo?.()?.resId ||
            false;

        try {
            let resModel = vp.resModel;
            let viewId = vp.viewId || false;
            let searchViewId = vp.searchViewId || false;
            let domain = Array.isArray(vp.domain) ? [...vp.domain] : [];
            let context = { ...(vp.context || {}) };
            let viewType = vp.viewType || "kanban";

            if (vp.actionXmlId || vp.actionId) {
                const act = await this.action.loadAction(vp.actionXmlId || vp.actionId, {
                    active_id: activeArticleId,
                    default_parent_id: activeArticleId,
                });
                if (act) {
                    resModel = resModel || act.res_model;
                    searchViewId = searchViewId || (Array.isArray(act.search_view_id) ? act.search_view_id[0] : act.search_view_id) || false;
                    if (Array.isArray(act.views)) {
                        const match = act.views.find((v) => v[1] === viewType);
                        if (match && match[0]) {
                            viewId = match[0];
                        }
                    }
                    if (!domain.length && resModel === "knowledge.article" && activeArticleId) {
                        domain = [
                            ["parent_id", "=", activeArticleId],
                            ["is_article_item", "=", true],
                        ];
                    }
                }
            }

            if (resModel === "knowledge.article" && activeArticleId) {
                context.active_id = context.active_id || activeArticleId;
                context.default_parent_id = context.default_parent_id || activeArticleId;
                context.default_is_article_item = true;
                if (!domain.length) {
                    domain = [
                        ["parent_id", "=", activeArticleId],
                        ["is_article_item", "=", true],
                    ];
                }
            }

            if (!resModel) {
                this.state.error = true;
                return;
            }

            this.state.resolvedViewProps = {
                resModel,
                type: viewType,
                viewId,
                searchViewId,
                domain,
                context,
                groupBy: vp.groupBy || [],
                loadActionMenus: false,
                loadIrFilters: false,
                display: {
                    controlPanel: {
                        "top-left": true,
                        "top-right": true,
                        "bottom-left": false,
                        "bottom-right": false,
                    },
                },
            };
            this.state.ready = true;
        } catch {
            this.state.error = true;
        }
    }

    onOpenFullScreen() {
        const vp = this.state.resolvedViewProps;
        if (!vp) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: this.displayTitle,
            res_model: vp.resModel,
            views: [
                [vp.viewId || false, vp.type],
                [false, "form"],
            ],
            domain: vp.domain,
            context: vp.context,
            target: "current",
        });
    }

    onStartRename() {
        this.state.titleDraft = this.displayTitle;
        this.state.editingTitle = true;
    }

    onCommitRename() {
        const nextTitle = (this.state.titleDraft || "").trim() || _t("Embedded View");
        this.embeddedState.viewProps = {
            ...this.rawViewProps,
            displayName: nextTitle,
        };
        this.state.editingTitle = false;
    }

    onRemoveView() {
        if (this.props.host && this.props.host.parentElement) {
            this.props.host.remove();
        }
    }
}

export const embeddedViewEmbedding = {
    name: "view",
    Component: EmbeddedViewComponent,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
    getStateChangeManager: (config) => new StateChangeManager(config),
};

export const readonlyEmbeddedViewEmbedding = {
    name: "view",
    Component: EmbeddedViewComponent,
    getProps: (host) => ({ host, readonly: true, ...getEmbeddedProps(host) }),
};
