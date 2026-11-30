// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, signal, t, useProps } from "@odoo/owl";
import { download } from "@web/core/network/download";
import { useService } from "@web/core/utils/hooks";
import { useModelWithSampleData } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { ActionHelper } from "@web/views/action_helper";
import { standardViewProps } from "@web/views/standard_view_props";

export class CompleteCohortController extends Component {
    static template = "web_cohort.CohortView";
    static components = { ActionHelper, CogMenu, Layout, SearchBar };

    props = useProps({
        ...standardViewProps,
        Model: t.function(),
        modelParams: t.object(),
        Renderer: t.function(),
    });

    rootRef = signal.ref();

    setup() {
        this.actionService = useService("action");
        this.ui = useService("ui");
        this.searchBarToggler = useSearchBarToggler();

        const viewId =
            (this.env.config && this.env.config.viewId) ||
            this.props.viewId ||
            (this.props.info && this.props.info.viewId) ||
            null;

        this.model = useModelWithSampleData(
            this.props.Model,
            { ...this.props.modelParams, viewId },
            this.modelOptions
        );

        useSetupAction({
            rootRef: this.rootRef,
            getContext: () => this.getContext(),
        });
    }

    get modelOptions() {
        return {
            lazy:
                !(this.env.config && this.env.config.isReloadingController) &&
                !this.env.inDialog &&
                Boolean(this.props.display && this.props.display.controlPanel),
        };
    }

    get showNoContent() {
        if (this.props.info && this.props.info.noContentHelp === false) {
            return false;
        }
        return Boolean(this.model.useSampleModel || !this.model.hasData());
    }

    getContext() {
        return {
            cohort_measure: this.model.metaData.measure,
            cohort_interval: this.model.metaData.interval,
        };
    }

    async onMeasureSelected(measure) {
        await this.model.updateMetaData({ measure });
    }

    async onIntervalSelected(interval) {
        await this.model.updateMetaData({ interval });
    }

    async onDownloadExcel() {
        if (!this.model.hasData() || this.model.useSampleModel) {
            return;
        }
        const payload = this.model.buildExportPayload();
        this.ui.block();
        try {
            await download({
                url: "/web/cohort/export",
                data: {
                    data: new Blob([JSON.stringify(payload)], { type: "application/json" }),
                },
            });
        } finally {
            this.ui.unblock();
        }
    }

    onRowClicked(row, newWindow = false) {
        const meta = this.model.metaData;
        if (meta.disableLinking || this.model.useSampleModel) {
            return;
        }
        const ctx = this.props.context || {};
        const actionViews = (this.env.config && this.env.config.views) || [];
        const findViewId = (vtype) => {
            const ctxKey = `${vtype}_view_id`;
            if (ctx[ctxKey]) {
                return ctx[ctxKey];
            }
            const found = actionViews.find((v) => v[1] === vtype);
            return found ? found[0] : false;
        };

        const combinedDomain = [...(this.props.domain || []), ...(row.domain || [])];
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: meta.title,
                res_model: meta.resModel,
                views: [
                    [findViewId("list"), "list"],
                    [findViewId("form"), "form"],
                ],
                view_mode: "list,form",
                target: "current",
                domain: combinedDomain,
                context: { ...ctx },
            },
            { newWindow }
        );
    }
}
