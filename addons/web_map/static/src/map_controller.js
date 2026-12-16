// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillDestroy, onWillStart, onWillUpdateProps, t, useProps } from "@odoo/owl";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { usePager } from "@web/search/pager_hook";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { CompleteMapModel } from "./map_model";
import { CompleteMapRenderer } from "./map_renderer";

export class CompleteMapController extends Component {
    static template = "web_map.MapView";
    static Model = CompleteMapModel;
    static Renderer = CompleteMapRenderer;
    static components = {
        CogMenu,
        CompleteMapRenderer,
        Layout,
        SearchBar,
    };

    props = useProps({
        ...standardViewProps,
        archInfo: t.object(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.dialogService = useService("dialog");
        this.notification = useService("notification");
        this.ui = useService("ui");
        this.searchBarToggler = useSearchBarToggler();

        const viewId =
            (this.env.config && this.env.config.viewId) || this.props.viewId || 0;
        const actionId =
            (this.env.config && this.env.config.actionId) || 0;

        this.model = new this.constructor.Model({
            orm: this.orm,
            notification: this.notification,
            resModel: this.props.resModel,
            fields: this.props.fields || {},
            archInfo: this.props.archInfo,
            viewId,
            actionId,
        });

        onWillStart(async () => {
            await this.model.load({
                domain: this.props.domain || [],
                context: this.props.context || {},
                groupBy: this.props.groupBy || [],
                orderBy: this.props.orderBy || [],
                offset: 0,
                limit: this.props.archInfo.limit || 80,
            });
        });

        onWillUpdateProps(async (nextProps) => {
            await this.model.load({
                domain: nextProps.domain || [],
                context: nextProps.context || {},
                groupBy: nextProps.groupBy || [],
                orderBy: nextProps.orderBy || [],
                offset: 0,
                limit: this.model.state.limit,
            });
        });

        onWillDestroy(() => {
            this.model.destroy();
        });

        usePager(() => this.pagerProps);

        useHotkey("c", () => {
            if (this.canCreate) {
                this.onCreateRecord();
            }
        });

        useHotkey("m", () => {
            this.onOpenGoogleMaps();
        });
    }

    get isMobile() {
        return Boolean(this.ui && this.ui.isSmall);
    }

    get canCreate() {
        return Boolean(
            !this.env.inDialog &&
                this.props.archInfo.activeActions &&
                this.props.archInfo.activeActions.create !== false
        );
    }

    get canEdit() {
        return Boolean(
            this.props.archInfo.activeActions &&
                this.props.archInfo.activeActions.edit !== false
        );
    }

    get pagerProps() {
        return {
            offset: this.model.state.offset,
            limit: this.model.state.limit,
            total: this.model.state.totalCount,
            onUpdate: async ({ offset, limit }) => {
                await this.model.load({
                    domain: this.props.domain || [],
                    context: this.props.context || {},
                    groupBy: this.props.groupBy || [],
                    orderBy: this.props.orderBy || [],
                    offset,
                    limit,
                });
            },
        };
    }

    get mapsTooltip() {
        return _t("Open visible locations and directions in Google Maps");
    }

    onCreateRecord() {
        if (this.props.createRecord) {
            this.props.createRecord();
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: this.props.resModel,
            views: [[false, "form"]],
            target: "current",
            context: this.props.context || {},
        });
    }

    onOpenGoogleMaps() {
        const url = this.model.buildGoogleMapsUrl();
        window.open(url, "_blank", "noopener");
    }

    onOpenRecord(resId, newWindow = false) {
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                res_model: this.props.resModel,
                res_id: resId,
                views: [[false, "form"]],
                target: "current",
                context: this.props.context || {},
            },
            { newWindow }
        );
    }

    onOpenMultiRecords(resIds, newWindow = false) {
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: this.props.archInfo.title || _t("Records"),
                res_model: this.props.resModel,
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                domain: [["id", "in", resIds]],
                target: "current",
                context: this.props.context || {},
            },
            { newWindow }
        );
    }

    onOpenUnlocatedModal(resId) {
        this.dialogService.add(
            FormViewDialog,
            {
                resModel: this.props.resModel,
                resId,
                context: this.props.context || {},
                onRecordSaved: async () => {
                    await this._reloadCurrentPage();
                },
            },
            {
                onClose: async () => {
                    await this._reloadCurrentPage();
                },
            }
        );
    }

    async _reloadCurrentPage() {
        await this.model.load({
            domain: this.props.domain || [],
            context: this.props.context || {},
            groupBy: this.props.groupBy || [],
            orderBy: this.props.orderBy || [],
            offset: this.model.state.offset,
            limit: this.model.state.limit,
        });
    }

    onOpenSettings() {
        this.actionService.doAction("base_setup.action_general_configuration");
    }
}
