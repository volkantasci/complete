// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onMounted, onWillUnmount, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class ConsolidationReportAction extends Component {
    static template = "complete_consolidation.ConsolidationReportAction";

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({
            loading: true,
            reportId: null,
            options: {},
            columnHeaders: [],
            columnSubheaders: [],
            lines: [],
            warnings: [],
            pnlReportId: false,
            openMenu: null,
            mobileFiltersOpen: false,
            customDateFrom: "",
            customDateTo: "",
        });
        this._searchTimer = null;
        this._mobileTitleEl = null;
        this._onResize = () => this.syncMobileNavTitle();
        this._onDocClick = (ev) => {
            if (!this.state.openMenu) {
                return;
            }
            const menuWrap = ev.target.closest(".o_cr_dropdown_wrap");
            if (!menuWrap) {
                this.state.openMenu = null;
            }
        };
        onMounted(async () => {
            document.addEventListener("click", this._onDocClick);
            window.addEventListener("resize", this._onResize);
            this.syncMobileNavTitle();
            await this.initReport();
        });
        onWillUnmount(() => {
            document.removeEventListener("click", this._onDocClick);
            window.removeEventListener("resize", this._onResize);
            this._removeMobileNavTitle();
            if (this._searchTimer) {
                clearTimeout(this._searchTimer);
            }
        });
    }

    _removeMobileNavTitle() {
        if (this._mobileTitleEl) {
            this._mobileTitleEl.remove();
            this._mobileTitleEl = null;
        }
    }

    syncMobileNavTitle() {
        const title =
            this.state.options.report_name ||
            this.props.action?.name ||
            "Financial Report";
        if (this.env.config?.setDisplayName) {
            this.env.config.setDisplayName(title);
        }
        const slot = document.querySelector(".o_main_navbar .o_navbar_breadcrumbs");
        const isMobile = window.innerWidth < 768;
        if (!slot || !isMobile) {
            this._removeMobileNavTitle();
            return;
        }
        if (!this._mobileTitleEl || !slot.contains(this._mobileTitleEl)) {
            this._removeMobileNavTitle();
            const span = document.createElement("span");
            span.className = "o_cr_mobile_nav_title";
            slot.appendChild(span);
            this._mobileTitleEl = span;
        }
        this._mobileTitleEl.textContent = title;
    }

    async initReport() {
        const ctx = this.props.action?.context || {};
        const params = this.props.action?.params || {};
        const requestedId = params.report_id || ctx.report_id || false;
        const xmlid = params.report_xmlid || ctx.report_xmlid || false;
        const reportId = await this.orm.call(
            "account.report",
            "resolve_consolidation_report_id",
            [requestedId, xmlid]
        );
        this.state.reportId = reportId;
        await this.reload(params.options || null);
    }

    async reload(customOptions = null) {
        if (!this.state.reportId) {
            return;
        }
        this.state.loading = true;
        try {
            const payload = await this.orm.call(
                "account.report",
                "get_report_information",
                [[this.state.reportId], customOptions ?? this.state.options]
            );
            this.state.options = payload.options || {};
            this.state.columnHeaders = payload.column_headers || [];
            this.state.columnSubheaders = payload.column_subheaders || [];
            this.state.lines = payload.lines || [];
            this.state.warnings = payload.warnings || [];
            this.state.pnlReportId = payload.pnl_report_id || false;
            this.state.customDateFrom = this.state.options.date?.date_from || "";
            this.state.customDateTo = this.state.options.date?.date_to || "";
            this.syncMobileNavTitle();
        } finally {
            this.state.loading = false;
        }
    }

    toggleMenu(name) {
        this.state.openMenu = this.state.openMenu === name ? null : name;
    }

    toggleMobileFilters() {
        this.state.mobileFiltersOpen = !this.state.mobileFiltersOpen;
    }

    async setDateFilter(filterKey) {
        this.state.openMenu = null;
        const next = {
            ...this.state.options,
            date: { ...(this.state.options.date || {}), filter: filterKey },
        };
        await this.reload(next);
    }

    onCustomDateFrom(ev) {
        this.state.customDateFrom = ev.target.value;
    }

    onCustomDateTo(ev) {
        this.state.customDateTo = ev.target.value;
    }

    async applyCustomDate() {
        this.state.openMenu = null;
        const next = {
            ...this.state.options,
            date: {
                ...(this.state.options.date || {}),
                filter: "custom",
                date_from: this.state.customDateFrom,
                date_to: this.state.customDateTo,
            },
        };
        await this.reload(next);
    }

    async setComparison(filterKey) {
        this.state.openMenu = null;
        const next = {
            ...this.state.options,
            comparison: {
                ...(this.state.options.comparison || {}),
                filter: filterKey,
                number_period: 1,
            },
        };
        await this.reload(next);
    }

    async toggleLedger(ledgerId) {
        const current = new Set(this.state.options.selected_ledger_ids || []);
        if (ledgerId === null) {
            current.clear();
        } else if (current.has(ledgerId)) {
            current.delete(ledgerId);
        } else {
            current.add(ledgerId);
        }
        const next = { ...this.state.options, selected_ledger_ids: [...current] };
        await this.reload(next);
    }

    async setHorizontalGroup(groupId) {
        this.state.openMenu = null;
        const next = {
            ...this.state.options,
            selected_horizontal_group_id: groupId || false,
        };
        await this.reload(next);
    }

    async toggleOption(key) {
        const next = { ...this.state.options, [key]: !this.state.options[key] };
        if (key === "unfold_all" && !next.unfold_all) {
            next.unfolded_lines = [];
        }
        await this.reload(next);
    }

    async setCurrencyTranslation(mode) {
        const next = { ...this.state.options, currency_translation: mode };
        await this.reload(next);
    }

    async setRoundingUnit(unitKey) {
        this.state.openMenu = null;
        const next = { ...this.state.options, rounding_unit: unitKey };
        await this.reload(next);
    }

    async switchVariant(variantId) {
        this.state.openMenu = null;
        this.state.reportId = variantId;
        await this.reload(this.state.options);
    }

    onSearchInput(ev) {
        const val = ev.target.value;
        this.state.options.filter_search_bar = val;
        if (this._searchTimer) {
            clearTimeout(this._searchTimer);
        }
        this._searchTimer = setTimeout(() => {
            this.reload({ ...this.state.options, filter_search_bar: val });
        }, 220);
    }

    async toggleLine(line) {
        if (!line.unfoldable) {
            return;
        }
        const current = new Set(this.state.options.unfolded_lines || []);
        if (line.unfolded) {
            current.delete(line.id);
        } else {
            current.add(line.id);
        }
        await this.reload({
            ...this.state.options,
            unfold_all: false,
            unfolded_lines: [...current],
        });
    }

    async onLineClick(line) {
        if (line.row_type === "link_pnl" && this.state.pnlReportId) {
            this.state.reportId = this.state.pnlReportId;
            await this.reload({
                selected_horizontal_group_id: this.state.options.selected_horizontal_group_id,
                selected_ledger_ids: this.state.options.selected_ledger_ids,
                consolidation: this.state.options.consolidation,
                hide_0_lines: this.state.options.hide_0_lines,
                companies_count: this.state.options.companies_count,
            });
            return;
        }
        if (line.unfoldable) {
            await this.toggleLine(line);
        } else if (line.auditable && line.aml_ids?.length) {
            await this.auditLine(line);
        }
    }

    async auditLine(line) {
        if (!line.aml_ids?.length) {
            return;
        }
        const action = await this.orm.call(
            "account.report",
            "action_audit_move_lines",
            [[this.state.reportId], line.aml_ids, this.state.options, line.name]
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    dismissWarning(warnId) {
        this.state.warnings = this.state.warnings.filter((w) => w.id !== warnId);
        if (warnId === "cta_notice") {
            this.state.options.dismissed_cta_warning = true;
        }
    }

    exportFile(fmt) {
        this.state.openMenu = null;
        if (!this.state.reportId) {
            return;
        }
        const q = new URLSearchParams({
            report_id: String(this.state.reportId),
            options: JSON.stringify(this.state.options || {}),
        });
        window.open(`/complete_consolidation/export/${fmt}?${q.toString()}`, "_blank");
    }

    get isSplitHorizontal() {
        return (
            this.state.options.split_horizontally &&
            this.state.options.report_kind === "balance_sheet"
        );
    }

    get splitLeftLines() {
        const idx = this.state.lines.findIndex((l) => l.id === "hdr_liab");
        return idx > 0 ? this.state.lines.slice(0, idx) : this.state.lines;
    }

    get splitRightLines() {
        const idx = this.state.lines.findIndex((l) => l.id === "hdr_liab");
        return idx > 0 ? this.state.lines.slice(idx) : [];
    }

    get renderPanes() {
        if (this.isSplitHorizontal) {
            return [
                { key: "left", lines: this.splitLeftLines },
                { key: "right", lines: this.splitRightLines },
            ];
        }
        return [{ key: "main", lines: this.state.lines || [] }];
    }

    isLedgerSelected(ledgerId) {
        return (this.state.options.selected_ledger_ids || []).includes(ledgerId);
    }

    get showComparisonPill() {
        const k = this.state.options.report_kind;
        return k === "balance_sheet" || k === "profit_and_loss";
    }
}

registry.category("actions").add("consolidation_account_report", ConsolidationReportAction);
