// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { canInsertInSpreadsheet, openSpreadsheetSelector } from "./insert_helpers";

patch(GraphRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this._spDialog = useService("dialog");
        this._spAction = useService("action");
        this._spOrm = useService("orm");
        this._spUi = useService("ui");
    },

    get canInsertInSpreadsheet() {
        return canInsertInSpreadsheet() && !(this._spUi && this._spUi.isSmall);
    },

    get isSpreadsheetInsertDisabled() {
        return Boolean(!this.model || !this.model.hasData() || this.model.useSampleModel);
    },

    onInsertGraphInSpreadsheet() {
        if (this.isSpreadsheetInsertDisabled) {
            return;
        }
        const meta = this.model.metaData || {};
        const searchParams = this.model.searchParams || {};
        openSpreadsheetSelector({
            env: this.env,
            dialogService: this._spDialog,
            actionService: this._spAction,
            orm: this._spOrm,
            type: "CHART",
            name: meta.title || _t("Graph"),
            buildInitParams: ({ name }) => ({
                name,
                model: meta.resModel,
                domain: searchParams.domain || [],
                context: searchParams.context || {},
                groupBy: [...(meta.groupBy || [])],
                measure: meta.measure || "__count",
                mode: meta.mode || "bar",
                order: meta.order || null,
                stacked: Boolean(meta.stacked),
                cumulated: Boolean(meta.cumulated),
            }),
        });
    },
});
