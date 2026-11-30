// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { canInsertInSpreadsheet, openSpreadsheetSelector } from "./insert_helpers";

const UNSUPPORTED_GRANULARITIES = new Set(["hour"]);

function getPivotDisabledReason(model) {
    if (!model) {
        return _t("Pivot data is not available.");
    }
    if (model.useSampleModel) {
        return _t("Sample data cannot be inserted into a spreadsheet.");
    }
    if (!model.hasData()) {
        return _t("No data is available to insert into a spreadsheet.");
    }
    const meta = model.metaData || {};
    if (!meta.activeMeasures || !meta.activeMeasures.length) {
        return _t("Select at least one measure before inserting into a spreadsheet.");
    }
    const allGroupBys = [...(meta.fullRowGroupBys || []), ...(meta.fullColGroupBys || [])];
    const seenFields = new Set();
    for (const gb of allGroupBys) {
        const [fieldName, granularity] = String(gb).split(":");
        if (granularity && UNSUPPORTED_GRANULARITIES.has(granularity)) {
            return _t("Hourly grouping is not supported in spreadsheet pivots.");
        }
        if (seenFields.has(fieldName)) {
            return _t("Duplicate group-by fields cannot be inserted into a spreadsheet.");
        }
        seenFields.add(fieldName);
    }
    return "";
}

function suggestPivotName(model) {
    const meta = (model && model.metaData) || {};
    const baseTitle = meta.title || _t("Pivot");
    const firstGb =
        (meta.fullRowGroupBys && meta.fullRowGroupBys[0]) ||
        (meta.fullColGroupBys && meta.fullColGroupBys[0]);
    if (!firstGb) {
        return baseTitle;
    }
    const [fname, granularity] = String(firstGb).split(":");
    const fdef = meta.fields && meta.fields[fname];
    const flabel = (fdef && fdef.string) || fname;
    if (granularity) {
        return _t("%(title)s by %(field)s (%(granularity)s)", {
            title: baseTitle,
            field: flabel,
            granularity,
        });
    }
    return _t("%(title)s by %(field)s", { title: baseTitle, field: flabel });
}

patch(PivotRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this._spDialog = useService("dialog");
        this._spAction = useService("action");
        this._spOrm = useService("orm");
    },

    get canInsertInSpreadsheet() {
        return canInsertInSpreadsheet();
    },

    get spreadsheetInsertDisabledReason() {
        return getPivotDisabledReason(this.model);
    },

    get isSpreadsheetInsertDisabled() {
        return Boolean(this.spreadsheetInsertDisabledReason);
    },

    onInsertPivotInSpreadsheet() {
        if (this.isSpreadsheetInsertDisabled) {
            return;
        }
        const meta = this.model.metaData || {};
        const searchParams = this.model.searchParams || {};
        const actionXmlId =
            (this.env.config && this.env.config.actionId && this.env.config.actionName) || "";
        const suggested = suggestPivotName(this.model);

        openSpreadsheetSelector({
            env: this.env,
            dialogService: this._spDialog,
            actionService: this._spAction,
            orm: this._spOrm,
            type: "PIVOT",
            name: suggested,
            buildInitParams: ({ name }) => ({
                name,
                model: meta.resModel,
                domain: searchParams.domain || [],
                context: searchParams.context || {},
                colGroupBys: [...(meta.fullColGroupBys || [])],
                rowGroupBys: [...(meta.fullRowGroupBys || [])],
                measures: [...(meta.activeMeasures || [])],
                sortedColumn: meta.sortedColumn || null,
                actionXmlId,
            }),
        });
    },
});
