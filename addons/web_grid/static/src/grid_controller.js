// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, onWillUpdateProps, t, useProps } from "@odoo/owl";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { getGridMeasureSpec } from "./grid_components";
import { GridModel, isoToday } from "./grid_model";
import { GridRenderer } from "./grid_renderer";

export class GridController extends Component {
    static template = "web_grid.GridController";
    static components = { CogMenu, GridRenderer, Layout, SearchBar };
    static Model = GridModel;
    static Renderer = GridRenderer;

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

        this.model = this.createModel();

        onWillStart(async () => {
            await this.model.load({
                domain: this.props.domain || [],
                context: this.props.context || {},
                groupBy: this.props.groupBy || [],
                keepAnchor: false,
            });
        });

        onWillUpdateProps(async (nextProps) => {
            await this.model.load({
                domain: nextProps.domain || [],
                context: nextProps.context || {},
                groupBy: nextProps.groupBy || [],
                keepAnchor: true,
            });
        });

        this._registerHotkeys();
    }

    createModel() {
        const ModelClass = this.constructor.Model;
        return new ModelClass({
            orm: this.orm,
            notification: this.notification,
            resModel: this.props.resModel,
            archInfo: this.props.archInfo,
            fields: this.props.fields || {},
            viewId: (this.env.config && this.env.config.viewId) || this.props.viewId,
            isMobile: this.isMobile,
        });
    }

    get isMobile() {
        return Boolean(this.ui && this.ui.isSmall);
    }

    get rendererProps() {
        return {
            model: this.model,
            archInfo: this.props.archInfo,
            isMobile: this.isMobile,
            formatValue: this.formatValue.bind(this),
            parseValue: this.parseValue.bind(this),
            onStepPeriod: this.onStepPeriod.bind(this),
            onGoToday: this.onGoToday.bind(this),
            onSelectRange: this.onSelectRange.bind(this),
            onToggleWeekends: this.onToggleWeekends.bind(this),
            onCommitCell: this.onCommitCell.bind(this),
            onDrilldownCell: this.onDrilldownCell.bind(this),
            onInlineAddLine: this.onInlineAddLine.bind(this),
            onRowPartClick: this.onRowPartClick.bind(this),
        };
    }

    get visibleHeaderButtons() {
        return (this.props.archInfo.buttons || []).filter((b) => b.name && b.string);
    }

    _registerHotkeys() {
        useHotkey("t", () => this.onGoToday());
        useHotkey("p", () => this.onStepPeriod(-1));
        useHotkey("n", () => this.onStepPeriod(1));
        useHotkey("i", () => {
            if (this.props.archInfo.create) {
                this.onOpenCreateDialog({ inline: true });
            }
        });
        for (const rng of this.props.archInfo.ranges || []) {
            if (rng.hotkey) {
                useHotkey(rng.hotkey, () => this.onSelectRange(rng.name));
            }
        }
        for (const btn of this.visibleHeaderButtons) {
            if (btn.hotkey) {
                useHotkey(btn.hotkey, () => this.onHeaderButtonClick(btn));
            }
        }
    }

    _reloadParams() {
        return {
            domain: this.props.domain || [],
            context: this.props.context || {},
            groupBy: this.props.groupBy || [],
        };
    }

    formatValue(val, opts = {}) {
        const spec = getGridMeasureSpec(this.props.archInfo.measureWidget);
        return spec.formatter(val, opts);
    }

    parseValue(rawText, opts = {}) {
        const spec = getGridMeasureSpec(this.props.archInfo.measureWidget);
        return spec.parser(rawText, opts);
    }

    async onStepPeriod(direction) {
        await this.model.stepPeriod(direction, this._reloadParams());
    }

    async onGoToday() {
        await this.model.goToday(this._reloadParams());
    }

    async onSelectRange(rangeName) {
        await this.model.setRange(rangeName, this._reloadParams());
    }

    async onToggleWeekends() {
        await this.model.toggleWeekends(this._reloadParams());
    }

    async onCommitCell(row, colIdx, newValue) {
        try {
            const res = await this.model.updateCell(row, colIdx, newValue);
            if (res && res.changed) {
                await this.model.load({ ...this._reloadParams(), keepAnchor: true });
            }
        } catch (err) {
            // Re-throw RedirectWarning / UserError through Odoo's standard error handler
            // or show clean notification
            throw err;
        }
    }

    async onDrilldownCell(row, colIdx) {
        const col = this.model.state.columns[colIdx];
        const cellDomain = this.model.getCellDomain(row, colIdx);
        const rowTitle = row.parts
            .map((p) => p.label)
            .filter(Boolean)
            .join(" / ");
        const title = `${rowTitle || this.props.archInfo.title} (${col.title})`;
        const views = this.isMobile
            ? [
                  [false, "kanban"],
                  [false, "form"],
              ]
            : [
                  [false, "list"],
                  [false, "form"],
              ];

        const ctx = { ...(this.props.context || {}) };
        ctx[`default_${this.props.archInfo.colField.name}`] = col.start;
        for (const [f, op, v] of row.domain) {
            if (op === "=" && v !== false) {
                ctx[`default_${f}`] = v;
            }
        }

        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: title,
            res_model: this.props.resModel,
            views,
            domain: cellDomain,
            context: ctx,
        });
    }

    _resolveDefaultCreateDate(section = null) {
        const today = isoToday();
        const anchor = this.model.state.anchor;
        const secResId = section && section.sectionInfo ? section.sectionInfo.res_id : false;
        const allCols = this.model.state.allColumns || [];
        if (anchor === today) {
            return anchor;
        }
        const anchorCol = allCols.find((c) => c.start === anchor);
        if (anchorCol && !this.model.isColumnUnavailable(anchorCol, secResId)) {
            return anchor;
        }
        const firstWorkday = allCols.find((c) => !this.model.isColumnUnavailable(c, secResId));
        return firstWorkday ? firstWorkday.start : anchor;
    }

    onOpenCreateDialog({ inline = false, section = null } = {}) {
        const ctx = { ...(this.props.context || {}) };
        const colName = this.props.archInfo.colField && this.props.archInfo.colField.name;
        if (colName) {
            ctx[`default_${colName}`] = this._resolveDefaultCreateDate(section);
        }
        if (section && section.sectionInfo && section.sectionInfo.value !== false) {
            ctx[`default_${section.sectionInfo.field}`] = section.sectionInfo.value;
        }

        this.dialogService.add(FormViewDialog, {
            resModel: this.props.resModel,
            viewId: this.props.archInfo.formViewId || false,
            title: inline ? _t("Add a Line") : _t("New Record"),
            context: ctx,
            canExpand: true,
            onRecordSaved: async (record) => {
                const recDate = record && record.data && colName ? record.data[colName] : null;
                let isoDate = null;
                if (recDate) {
                    isoDate =
                        typeof recDate.toISODate === "function"
                            ? recDate.toISODate()
                            : String(recDate).slice(0, 10);
                }
                const inRange =
                    !isoDate ||
                    (isoDate >= this.model.state.startDate && isoDate <= this.model.state.endDate);
                if (!inRange) {
                    this.notification.add(
                        _t("Entry saved for %s outside the currently displayed period.", isoDate),
                        { type: "success" }
                    );
                } else {
                    await this.model.load({ ...this._reloadParams(), keepAnchor: true });
                }
            },
        });
    }

    onInlineAddLine(section) {
        this.onOpenCreateDialog({ inline: true, section });
    }

    async onRowPartClick(part, row) {
        const fspec = (row.rowFieldSpecs || []).find((f) => f.name === part.field);
        const relation = (fspec && fspec.relation) || (this.props.fields[part.field] || {}).relation;
        if (!relation || !part.res_id) {
            return;
        }
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: relation,
            res_id: part.res_id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async onHeaderButtonClick(btn) {
        const periodDomain = [
            ...(this.props.domain || []),
            [this.props.archInfo.colField.name, ">=", this.model.state.startDate],
            [this.props.archInfo.colField.name, "<=", this.model.state.endDate],
        ];
        const ids = await this.orm.search(this.props.resModel, periodDomain, {
            context: this.props.context || {},
        });
        const res = await this.orm.call(this.props.resModel, btn.name, [ids], {
            context: this.props.context || {},
        });
        if (res && typeof res === "object" && res.type) {
            await this.actionService.doAction(res);
        }
        await this.model.load({ ...this._reloadParams(), keepAnchor: true });
    }
}
