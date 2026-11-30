// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { KeepLast, Race } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";
import { COHORT_INTERVAL_OPTIONS } from "./cohort_arch_parser";

const VALID_INTERVAL_SET = new Set(COHORT_INTERVAL_OPTIONS.map((i) => i.key));

export class CompleteCohortModel extends Model {
    setup(params) {
        this.keepLast = new KeepLast();
        this.race = new Race();
        this.viewId = params.viewId || null;

        this.metaData = {
            resModel: params.resModel,
            title: params.title || _t("Untitled"),
            fields: params.fields || {},
            fieldAttrs: params.fieldAttrs || {},
            widgets: params.widgets || {},
            dateStart: params.dateStart,
            dateStop: params.dateStop,
            dateStartString: params.dateStartString || params.dateStart,
            dateStopString: params.dateStopString || params.dateStop,
            mode: params.mode || "retention",
            timeline: params.timeline || "forward",
            interval: this._resolveInitialInterval(params.interval || "day"),
            measure: params.measure || "__count",
            disableLinking: Boolean(params.disableLinking),
            measures: this._computeMeasures(params.fields || {}, params.fieldAttrs || {}),
        };

        this.searchParams = {
            domain: [],
            context: {},
        };

        this.data = {
            rows: [],
            avg: { avg_value: 0, columns_avg: {} },
        };
    }

    _scaleStorageKey() {
        return `scaleOf-viewId-${this.viewId || this.metaData.resModel}`;
    }

    _resolveInitialInterval(archInterval) {
        try {
            const saved = window.localStorage.getItem(this._scaleStorageKey());
            if (saved && VALID_INTERVAL_SET.has(saved)) {
                return saved;
            }
        } catch {
            // Ignore storage restrictions
        }
        return VALID_INTERVAL_SET.has(archInterval) ? archInterval : "day";
    }

    _saveInterval(interval) {
        try {
            window.localStorage.setItem(this._scaleStorageKey(), interval);
        } catch {
            // Ignore storage restrictions
        }
    }

    _computeMeasures(fields, fieldAttrs) {
        const list = [];
        for (const [fname, fdef] of Object.entries(fields || {})) {
            if (fname === "id") {
                continue;
            }
            const attrs = fieldAttrs[fname] || {};
            if (attrs.isInvisible) {
                continue;
            }
            const isSummable = fdef.aggregator === "sum";
            const isDistinctM2o =
                fdef.type === "many2one" &&
                fdef.store !== false &&
                fdef.aggregator === "count_distinct";
            if (!isSummable && !isDistinctM2o) {
                continue;
            }
            list.push({
                name: fname,
                string: attrs.string || fdef.string || fname,
                type: fdef.type,
                widget: attrs.widget || null,
                digits: fdef.digits,
                help: fdef.help || "",
            });
        }
        list.sort((a, b) => a.string.localeCompare(b.string));
        list.push({
            name: "__count",
            string: _t("Count"),
            type: "integer",
            widget: null,
            help: "",
        });
        return list;
    }

    get activeMeasureObj() {
        return (
            this.metaData.measures.find((m) => m.name === this.metaData.measure) ||
            this.metaData.measures[this.metaData.measures.length - 1]
        );
    }

    get activeIntervalLabel() {
        const opt = COHORT_INTERVAL_OPTIONS.find((i) => i.key === this.metaData.interval);
        return opt ? opt.label : this.metaData.interval;
    }

    hasData() {
        return Array.isArray(this.data.rows) && this.data.rows.length > 0;
    }

    async load(searchParams) {
        const domain = (searchParams && searchParams.domain) || [];
        const context = (searchParams && searchParams.context) || {};
        this.searchParams = { domain, context };

        if (context.cohort_measure) {
            const exists = this.metaData.measures.some((m) => m.name === context.cohort_measure);
            if (exists) {
                this.metaData.measure = context.cohort_measure;
            }
        }
        if (context.cohort_interval && VALID_INTERVAL_SET.has(context.cohort_interval)) {
            this.metaData.interval = context.cohort_interval;
        }

        await this._fetchData();
    }

    async updateMetaData(patch = {}) {
        if (patch.interval && VALID_INTERVAL_SET.has(patch.interval)) {
            this.metaData.interval = patch.interval;
            this._saveInterval(patch.interval);
        }
        if (patch.measure) {
            this.metaData.measure = patch.measure;
        }
        await this._fetchData();
        this.notify();
    }

    async _fetchData() {
        const { resModel, dateStart, dateStop, measure, interval, mode, timeline } = this.metaData;
        const { domain, context } = this.searchParams;
        const report = await this.keepLast.add(
            this.race.add(
                this.orm.call(
                    resModel,
                    "get_cohort_data",
                    [],
                    {
                        date_start: dateStart,
                        date_stop: dateStop,
                        measure,
                        interval,
                        domain,
                        mode,
                        timeline,
                        context,
                    }
                )
            )
        );
        this.data = report || { rows: [], avg: { avg_value: 0, columns_avg: {} } };
    }

    buildExportPayload() {
        const mObj = this.activeMeasureObj;
        return {
            title: this.metaData.title,
            model: this.metaData.resModel,
            interval_string: String(this.activeIntervalLabel),
            measure_string: String(mObj ? mObj.string : _t("Count")),
            date_start_string: String(this.metaData.dateStartString),
            date_stop_string: String(this.metaData.dateStopString),
            timeline: this.metaData.timeline,
            report: this.data,
        };
    }
}
