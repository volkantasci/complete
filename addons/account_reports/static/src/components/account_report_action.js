// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onMounted, onWillUnmount, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";

const AUDIT_CYCLE = ["todo", "reviewed", "supervised", "anomaly"];
const AUDIT_LABELS = {
    todo: "To Review",
    reviewed: "Reviewed",
    supervised: "Supervised",
    anomaly: "Anomaly",
};

function parseQuickDateText(rawText, mode) {
    const clean = (rawText || "").trim();
    if (!clean) {
        return null;
    }
    const yearMatch = /^(\d{4})$/.exec(clean);
    if (yearMatch) {
        const y = yearMatch[1];
        return { date_from: `${y}-01-01`, date_to: `${y}-12-31` };
    }
    const qMatch = /^[Qq]([1-4])\s*(\d{4})$/.exec(clean);
    if (qMatch) {
        const q = Number(qMatch[1]);
        const y = Number(qMatch[2]);
        const sm = String((q - 1) * 3 + 1).padStart(2, "0");
        const em = q * 3;
        const lastDay = new Date(y, em, 0).getDate();
        return {
            date_from: `${y}-${sm}-01`,
            date_to: `${y}-${String(em).padStart(2, "0")}-${String(lastDay).padStart(2, "0")}`,
        };
    }
    const ymMatch = /^(\d{4})[-/](\d{1,2})$/.exec(clean);
    if (ymMatch) {
        const y = Number(ymMatch[1]);
        const m = Number(ymMatch[2]);
        if (m >= 1 && m <= 12) {
            const lastDay = new Date(y, m, 0).getDate();
            const mm = String(m).padStart(2, "0");
            return { date_from: `${y}-${mm}-01`, date_to: `${y}-${mm}-${String(lastDay).padStart(2, "0")}` };
        }
    }
    const isoMatch = /^(\d{4}-\d{2}-\d{2})$/.exec(clean);
    if (isoMatch) {
        const d = isoMatch[1];
        return mode === "single" ? { date_from: `${d.slice(0, 4)}-01-01`, date_to: d } : { date_from: d, date_to: d };
    }
    return null;
}

class ArIcon extends Component {
    static template = "account_reports.ArIcon";
    props = useProps({
        name: t.string(),
        size: t.number().optional(),
        class: t.string().optional(),
        filled: t.boolean().optional(),
    });
}

export class DeferralWarningPopover extends Component {
    static template = "account_reports.DeferralWarningPopover";
    props = useProps({
        popup: t.object(),
        onView: t.function(),
        onClose: t.function(),
    });
}

export class AccountReportAction extends Component {
    static template = "account_reports.AccountReportAction";
    static components = { ArIcon, DeferralWarningPopover };

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.reloadKey = "account_reports_company_reload_action";
        this.loadSeq = 0;
        this.dataSeq = 0;
        this.lineReqSeq = new Map();
        this.state = proxy({
            loading: true,
            reportId: null,
            options: {},
            headerRows: [],
            columns: [],
            lines: [],
            warnings: [],
            accrualInfo: null,
            activeEntriesAction: null,
            buttons: [],
            cogButtons: [],
            isLegacyConsolidation: false,
            openMenu: null,
            mobileFiltersOpen: false,
            searchQuery: "",
            hideZeroClient: false,
            splitHorizontally: false,
            customDateFrom: "",
            customDateTo: "",
            dateQuickText: "",
            cmpPeriods: 1,
            cmpDateFrom: "",
            cmpDateTo: "",
            partnerSearch: "",
            newBudgetName: "",
            agingInterval: 30,
            rateDrafts: {},
            editingKey: null,
            editingValue: "",
            chatterTarget: null,
            chatterMessages: [],
            chatterDraft: "",
            chatterIsNote: true,
            deferralPopup: null,
        });
        this._onDocClick = (ev) => {
            if (this.state.openMenu && !ev.target.closest(".o_ar_dropdown")) {
                this.state.openMenu = null;
            }
            if (this.state.deferralPopup && !ev.target.closest(".o_ar_deferral_popover")) {
                this.state.deferralPopup = null;
            }
        };
        onMounted(() => {
            document.addEventListener("click", this._onDocClick);
            this._bootstrap();
        });
        onWillUnmount(() => {
            document.removeEventListener("click", this._onDocClick);
        });
    }

    get isDebugMode() {
        return Boolean(odoo?.debug);
    }

    get showSearchBar() {
        return Boolean(this.state.options.search_bar || this.state.lines.length > 12);
    }

    get hasLeafHeaderLabels() {
        return this.state.columns.some((c) => Boolean(c.name));
    }

    get datePresets() {
        const mode = this.state.options.date?.mode || "range";
        if (mode === "single") {
            return [
                { key: "today", label: "Today" },
                { key: "this_month", label: "End of This Month" },
                { key: "this_quarter", label: "End of This Quarter" },
                { key: "this_year", label: "End of This Year" },
                { key: "previous_month", label: "End of Last Month" },
                { key: "previous_quarter", label: "End of Last Quarter" },
                { key: "previous_year", label: "End of Last Year" },
            ];
        }
        return [
            { key: "this_month", label: "This Month" },
            { key: "this_quarter", label: "This Quarter" },
            { key: "this_year", label: "This Year" },
            { key: "previous_month", label: "Last Month" },
            { key: "previous_quarter", label: "Last Quarter" },
            { key: "previous_year", label: "Last Year" },
        ];
    }

    get partnersLabel() {
        const names = [
            ...(this.state.options.selected_partner_names || []),
            ...(this.state.options.selected_category_names || []),
        ];
        if (!names.length) {
            return "Partners";
        }
        return names.length <= 2 ? names.join(", ") : `${names[0]} (+${names.length - 1})`;
    }

    get filteredPartners() {
        const q = (this.state.partnerSearch || "").trim().toLowerCase();
        const all = this.state.options.available_partners || [];
        return q ? all.filter((p) => (p.name || "").toLowerCase().includes(q)).slice(0, 50) : all.slice(0, 50);
    }

    get hasAnalyticFilter() {
        const o = this.state.options;
        return Boolean(
            (o.analytic_accounts || []).length ||
                (o.analytic_plans || []).length ||
                (o.analytic_accounts_groupby || []).length ||
                (o.analytic_plans_groupby || []).length
        );
    }

    get roundingUnits() {
        if (this.state.options.rounding_unit_names) {
            return this.state.options.rounding_unit_names;
        }
        return (this.state.options.rounding_units || []).map((u) => ({ id: u.key, name: u.label }));
    }

    get currencyRateList() {
        const rates = this.state.options.currency_rates || {};
        return Object.entries(rates).map(([key, val]) => ({
            key,
            name: val.currency_name || key,
            rate: val.rate,
        }));
    }

    get visibleLines() {
        let rows = this.state.lines;
        if (this.state.hideZeroClient) {
            rows = rows.filter((ln) => {
                if (ln.is_section_bar || ln.is_load_more || ln.is_total) {
                    return true;
                }
                const cols = ln.columns || [];
                return cols.some((c) => !c.is_zero && c.no_format !== 0 && c.no_format !== null && c.name !== "");
            });
        }
        const q = (this.state.searchQuery || "").trim().toLowerCase();
        if (!q) {
            return rows;
        }
        const byId = new Map(rows.map((r) => [r.id, r]));
        const childrenByParent = new Map();
        for (const r of rows) {
            if (r.parent_id) {
                if (!childrenByParent.has(r.parent_id)) {
                    childrenByParent.set(r.parent_id, []);
                }
                childrenByParent.get(r.parent_id).push(r.id);
            }
        }
        const keep = new Set();
        const addDescendants = (id) => {
            for (const cid of childrenByParent.get(id) || []) {
                if (!keep.has(cid)) {
                    keep.add(cid);
                    addDescendants(cid);
                }
            }
        };
        for (const r of rows) {
            const hay = `${r.name || ""} ${(r.columns || []).map((c) => c.name || "").join(" ")}`.toLowerCase();
            if (hay.includes(q)) {
                keep.add(r.id);
                addDescendants(r.id);
                let pid = r.parent_id;
                while (pid && byId.has(pid)) {
                    keep.add(pid);
                    pid = byId.get(pid).parent_id;
                }
            }
        }
        return rows.filter((r) => keep.has(r.id));
    }

    get leftSplitLines() {
        return this.visibleLines.filter((ln) => ln.horizontal_split_side !== "right");
    }

    get rightSplitLines() {
        return this.visibleLines.filter((ln) => ln.horizontal_split_side === "right");
    }

    _storageKey(reportId, opts = null) {
        const rawIds = opts?.company_ids?.length
            ? opts.company_ids
            : this.state.options.company_ids?.length
              ? this.state.options.company_ids
              : this.activeCompanyIds || [];
        const cids = [...rawIds].sort((a, b) => a - b).join(",") || "default";
        return `complete_ar_opts:${reportId}:${cids}`;
    }

    _saveOptions(opts) {
        if (!this.state.reportId || this.state.isLegacyConsolidation) {
            return;
        }
        try {
            const slim = {
                date: opts.date,
                comparison: opts.comparison,
                line_comparison_id: opts.line_comparison_id,
                selected_journal_ids: opts.selected_journal_ids,
                selected_journal_group_id: opts.selected_journal_group_id,
                account_type: opts.account_type,
                partner_ids: opts.partner_ids,
                partner_categories: opts.partner_categories,
                analytic_accounts: opts.analytic_accounts,
                analytic_plans: opts.analytic_plans,
                analytic_accounts_groupby: opts.analytic_accounts_groupby,
                analytic_plans_groupby: opts.analytic_plans_groupby,
                selected_horizontal_group_id: opts.selected_horizontal_group_id,
                selected_budget_ids: opts.selected_budget_ids,
                budget_show_all_accounts: opts.budget_show_all_accounts,
                tax_unit: opts.tax_unit,
                all_entries: opts.all_entries,
                cash_basis: opts.cash_basis,
                unreconciled: opts.unreconciled,
                unfold_all: opts.unfold_all,
                unfolded_lines: opts.unfolded_lines,
                hierarchy: opts.hierarchy,
                hide_0_lines: opts.hide_0_lines,
                split_horizontally: opts.split_horizontally,
                rounding_unit: opts.rounding_unit,
                aging_interval: opts.aging_interval,
                aging_based_on: opts.aging_based_on,
                deferred_grouping: opts.deferred_grouping,
                order_column: opts.order_column,
                dismissed_warnings: opts.dismissed_warnings,
            };
            if (opts.company_ids?.length) {
                this.activeCompanyIds = [...opts.company_ids];
            }
            sessionStorage.setItem(this._storageKey(this.state.reportId, opts), JSON.stringify(slim));
        } catch {
            // ignore sessionStorage quota errors
        }
    }

    async _bootstrap() {
        const act = this.props.action || {};
        const ctx = act.context || {};
        const params = act.params || {};
        const storedRaw = (() => {
            try {
                return sessionStorage.getItem(this.reloadKey);
            } catch {
                return null;
            }
        })();
        if (storedRaw) {
            try {
                sessionStorage.removeItem(this.reloadKey);
            } catch {
                // ignore storage errors
            }
        }
        const reqCompanies = ctx.allowed_company_ids;
        const activeCompanies = (user.activeCompanies || []).map((c) => c.id);
        if (
            Array.isArray(reqCompanies) &&
            reqCompanies.length &&
            (reqCompanies.length !== activeCompanies.length ||
                reqCompanies.some((cid) => !activeCompanies.includes(cid)) ||
                reqCompanies[0] !== activeCompanies[0])
        ) {
            try {
                sessionStorage.setItem(
                    this.reloadKey,
                    JSON.stringify({
                        context: ctx,
                        params,
                        action: { ...act, context: { ...ctx, allowed_company_ids: undefined } },
                    })
                );
            } catch {
                // ignore storage errors
            }
            await user.activateCompanies(reqCompanies, {
                includeChildCompanies: false,
                reload: false,
            });
            window.location.reload();
            return;
        }
        if (storedRaw) {
            try {
                const restored = JSON.parse(storedRaw);
                Object.assign(ctx, restored.context || {});
                Object.assign(params, restored.params || {});
            } catch {
                // ignore malformed storage payload
            }
        }
        const resolved = await this.orm.call("account.report", "resolve_report_for_client", [], {
            report_id: params.report_id || ctx.report_id || false,
            report_xmlid: params.report_xmlid || ctx.report_xmlid || false,
            no_reroute: Boolean(ctx.no_reroute),
        });
        if (!resolved || !resolved.report_id) {
            this.state.loading = false;
            return;
        }
        this.state.reportId = resolved.report_id;
        this.activeCompanyIds = resolved.company_ids || [];
        let initialOpts = params.options || null;
        if (!initialOpts) {
            try {
                const raw = sessionStorage.getItem(this._storageKey(resolved.report_id));
                if (raw) {
                    initialOpts = JSON.parse(raw);
                }
            } catch {
                initialOpts = null;
            }
        }
        await this.loadReport(initialOpts || {});
    }

    _applyPayload(payload) {
        const opts = payload.options || {};
        this.state.options = opts;
        if (payload.column_headers_render_data) {
            this.state.isLegacyConsolidation = false;
            this.state.headerRows = payload.column_headers_render_data.header_rows || [];
            this.state.columns = payload.column_headers_render_data.columns || [];
            this.state.lines = payload.lines || [];
            this.state.buttons = payload.buttons || [];
            this.state.cogButtons = payload.cog_buttons || [];
        } else {
            // Backward-compatible render path for complete_consolidation seeded statements
            this.state.isLegacyConsolidation = true;
            this.state.headerRows = (payload.column_headers || []).length
                ? [payload.column_headers.map((h) => ({ name: h.label, colspan: h.colspan || 1, shaded: Boolean(h.alt) }))]
                : [];
            this.state.columns = (payload.column_subheaders || payload.column_headers || []).map((c) => ({
                name: c.label || "",
                figure_type: c.align === "left" ? "string" : "monetary",
                shaded: Boolean(c.alt),
            }));
            this.state.lines = (payload.lines || []).map((ln) => ({
                ...ln,
                is_section_bar: ln.row_type === "section",
                is_total: ln.row_type === "total" || ln.row_type === "subtotal",
                columns: (ln.columns || []).map((c) => ({
                    name: c.formatted !== undefined ? c.formatted : c.text || "",
                    no_format: c.value !== undefined ? c.value : null,
                    is_zero: Boolean(c.is_zero),
                    figure_type: c.value !== undefined ? "monetary" : "string",
                    shaded: Boolean(c.alt),
                })),
            }));
            this.state.buttons = [];
            this.state.cogButtons = [];
        }
        this.state.warnings = payload.warnings || [];
        this.state.accrualInfo = payload.accrual_info || null;
        this.state.activeEntriesAction = payload.active_entries_action || null;
        this.state.hideZeroClient = opts.hide_0_lines === "always" || opts.hide_0_lines === true;
        this.state.splitHorizontally = Boolean(opts.split_horizontally);
        this.state.customDateFrom = opts.date?.date_from || "";
        this.state.customDateTo = opts.date?.date_to || "";
        this.state.cmpPeriods = opts.comparison?.number_period || 1;
        this.state.cmpDateFrom = opts.comparison?.date_from || "";
        this.state.cmpDateTo = opts.comparison?.date_to || "";
        this.state.agingInterval = opts.aging_interval || 30;
        const drafts = {};
        for (const [k, v] of Object.entries(opts.currency_rates || {})) {
            drafts[k] = v.rate;
        }
        this.state.rateDrafts = drafts;
        this._saveOptions(opts);
        this.state.searchQuery = opts.filter_search_bar || this.state.searchQuery || "";
    }

    async loadReport(nextOptions) {
        if (!this.state.reportId) {
            return;
        }
        const seq = ++this.loadSeq;
        const dataSeq = ++this.dataSeq;
        this.state.loading = true;
        const optsToSend = {
            ...nextOptions,
            filter_search_bar: (this.state.searchQuery || "").trim(),
        };
        try {
            const payload = await this.orm.call(
                "account.report",
                "get_report_information",
                [[this.state.reportId], optsToSend]
            );
            if (seq !== this.loadSeq) {
                return;
            }
            if (dataSeq !== this.dataSeq) {
                return;
            }
            this._applyPayload(payload);
        } finally {
            if (seq === this.loadSeq) {
                this.state.loading = false;
            }
        }
    }

    _cloneOptions(patch = {}) {
        return { ...JSON.parse(JSON.stringify(this.state.options || {})), ...patch };
    }

    toggleMenu(key) {
        this.state.openMenu = this.state.openMenu === key ? null : key;
    }

    isNumericCol(col) {
        const ft = col?.figure_type || "monetary";
        return ["monetary", "percentage", "float", "integer"].includes(ft);
    }

    rowClasses(line) {
        const cls = [];
        if (line.is_section_bar) {
            cls.push("is-section-bar");
        } else if ((line.level || 0) <= 1) {
            cls.push("is-level-1");
        }
        if (line.is_total) {
            cls.push("is-total");
        }
        if (line.is_load_more) {
            cls.push("is-load-more");
        }
        return cls.join(" ");
    }

    cellClasses(cell, col) {
        const cls = [];
        if (this.isNumericCol(col || cell)) {
            cls.push("is-num");
        }
        if (col?.shaded || cell?.shaded) {
            cls.push("is-shaded");
        }
        if (cell?.is_zero) {
            cls.push("is-zero");
        }
        if (cell?.color_class) {
            cls.push(cell.color_class);
        }
        return cls.join(" ");
    }

    auditStatusLabel(code) {
        return AUDIT_LABELS[code] || "To Review";
    }

    async onHeaderButton(btn) {
        this.state.openMenu = null;
        const opts = this._cloneOptions({
            hide_0_lines: this.state.hideZeroClient ? "always" : "never",
            split_horizontally: this.state.splitHorizontally,
        });
        const act = await this.orm.call(
            "account.report",
            "dispatch_report_action",
            [[this.state.reportId], opts, btn.action, btn.action_param || null]
        );
        if (act && act.type !== "ir.actions.act_window_close") {
            await this.actionService.doAction(act);
        }
    }

    async onOpenReportForm() {
        this.state.openMenu = null;
        const act = await this.orm.call("account.report", "action_open_report_form", [[this.state.reportId]]);
        await this.actionService.doAction(act);
    }

    async onSwitchVariant(variantId) {
        this.state.openMenu = null;
        this.state.reportId = variantId;
        await this.loadReport(this._cloneOptions({ unfolded_lines: [] }));
    }

    async onEnableMoreVariants() {
        this.state.openMenu = null;
        const act = await this.orm.call("account.report", "action_view_all_variants", [[this.state.reportId]]);
        await this.actionService.doAction(act);
    }

    async applyDatePreset(filterKey, offset) {
        this.state.openMenu = null;
        const opts = this._cloneOptions();
        opts.date = { ...opts.date, filter: filterKey, period: offset };
        await this.loadReport(opts);
    }

    async stepDatePreset(filterKey, delta) {
        const opts = this._cloneOptions();
        const base = opts.date?.filter === filterKey ? Number(opts.date.period || 0) : 0;
        opts.date = { ...opts.date, filter: filterKey, period: base + delta };
        await this.loadReport(opts);
    }

    async applyCustomDates() {
        this.state.openMenu = null;
        const opts = this._cloneOptions();
        opts.date = {
            ...opts.date,
            filter: "custom",
            period: 0,
            date_from: this.state.customDateFrom || opts.date.date_from,
            date_to: this.state.customDateTo || opts.date.date_to,
        };
        await this.loadReport(opts);
    }

    async onDateQuickKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        const parsed = parseQuickDateText(this.state.dateQuickText, this.state.options.date?.mode);
        if (!parsed) {
            return;
        }
        this.state.customDateFrom = parsed.date_from;
        this.state.customDateTo = parsed.date_to;
        this.state.dateQuickText = "";
        await this.applyCustomDates();
    }

    async applyComparison(filterKey) {
        this.state.openMenu = null;
        const opts = this._cloneOptions({ line_comparison_id: false });
        opts.comparison = {
            ...(opts.comparison || {}),
            filter: filterKey,
            number_period: Math.max(1, Math.min(12, Number(this.state.cmpPeriods) || 1)),
            date_from: this.state.cmpDateFrom,
            date_to: this.state.cmpDateTo,
        };
        await this.loadReport(opts);
    }

    async onChangeCmpOrder(ev) {
        const opts = this._cloneOptions();
        opts.comparison = { ...opts.comparison, period_order: ev.target.value };
        await this.loadReport(opts);
    }

    async onChangeCmpDisplay(ev) {
        const opts = this._cloneOptions();
        opts.comparison = { ...opts.comparison, display_mode: ev.target.value };
        await this.loadReport(opts);
    }

    async onChangeLineComparison(ev) {
        this.state.openMenu = null;
        const opts = this._cloneOptions({ line_comparison_id: ev.target.value || false });
        if (ev.target.value) {
            opts.comparison = { ...opts.comparison, filter: "no_comparison" };
        }
        await this.loadReport(opts);
    }

    async onToggleJournalGroup(groupId) {
        const cur = this.state.options.selected_journal_group_id;
        await this.loadReport(
            this._cloneOptions({
                selected_journal_group_id: cur === groupId ? false : groupId,
                selected_journal_ids: [],
            })
        );
    }

    async onToggleJournal(journalId) {
        const cur = new Set(this.state.options.selected_journal_ids || []);
        if (cur.has(journalId)) {
            cur.delete(journalId);
        } else {
            cur.add(journalId);
        }
        await this.loadReport(
            this._cloneOptions({ selected_journal_ids: [...cur], selected_journal_group_id: false })
        );
    }

    async onResetJournals() {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ selected_journal_ids: [], selected_journal_group_id: false }));
    }

    async onToggleAccountType(typeId) {
        const opts = this._cloneOptions();
        opts.account_type = (opts.account_type || []).map((a) =>
            a.id === typeId ? { ...a, selected: !a.selected } : a
        );
        await this.loadReport(opts);
    }

    async onToggleIdOption(key, itemId) {
        const cur = new Set(this.state.options[key] || []);
        if (cur.has(itemId)) {
            cur.delete(itemId);
        } else {
            cur.add(itemId);
        }
        await this.loadReport(this._cloneOptions({ [key]: [...cur] }));
    }

    async onClearPartners() {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ partner_ids: [], partner_categories: [] }));
    }

    async onSelectHorizontalGroup(groupId) {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ selected_horizontal_group_id: groupId }));
    }

    async onSelectTaxUnit(unitVal) {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ tax_unit: unitVal }));
    }

    async onOpenBudget(budgetId) {
        this.state.openMenu = null;
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "account.report.budget",
            res_id: budgetId,
            view_mode: "form",
            views: [[false, "form"]],
        });
    }

    async onCreateBudget() {
        const name = (this.state.newBudgetName || "").trim();
        if (!name) {
            return;
        }
        const created = await this.orm.call("account.report", "action_quick_create_budget", [[this.state.reportId], name]);
        this.state.newBudgetName = "";
        const sel = [...(this.state.options.selected_budget_ids || []), created.id];
        await this.loadReport(this._cloneOptions({ selected_budget_ids: sel }));
    }

    async onSetOption(key, value) {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ [key]: value }));
    }

    async onApplyAgingInterval() {
        this.state.openMenu = null;
        const days = Math.max(1, Math.min(365, Number(this.state.agingInterval) || 30));
        await this.loadReport(this._cloneOptions({ aging_interval: days }));
    }

    async onApplyRates() {
        this.state.openMenu = null;
        const opts = this._cloneOptions();
        for (const [k, raw] of Object.entries(this.state.rateDrafts)) {
            const parsed = Number(raw);
            if (opts.currency_rates?.[k] && parsed > 0) {
                opts.currency_rates[k].rate = parsed;
            }
        }
        await this.loadReport(opts);
    }

    async onToggleBoolOption(key) {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ [key]: !this.state.options[key] }));
    }

    onToggleHideZero() {
        this.state.hideZeroClient = !this.state.hideZeroClient;
        this.state.options.hide_0_lines = this.state.hideZeroClient ? "always" : "never";
        this._saveOptions(this.state.options);
    }

    onToggleSplitHorizontally() {
        this.state.splitHorizontally = !this.state.splitHorizontally;
        this.state.options.split_horizontally = this.state.splitHorizontally;
        this._saveOptions(this.state.options);
    }

    async onSelectRounding(unitId) {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ rounding_unit: unitId }));
    }

    async onSortColumn(colIndex) {
        const cur = this.state.options.order_column || {};
        const nextDir = cur.expression_label === this.state.columns[colIndex]?.expression_label && cur.direction === "ASC"
            ? "DESC"
            : "ASC";
        await this.loadReport(
            this._cloneOptions({
                order_column: {
                    index: colIndex,
                    expression_label: this.state.columns[colIndex]?.expression_label,
                    direction: nextDir,
                },
            })
        );
    }

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
    }

    onClearSearch() {
        this.state.searchQuery = "";
    }

    onOpenDeferralWarning(line, cell, ev) {
        if (ev) {
            ev.stopPropagation();
        }
        if (
            this.state.deferralPopup &&
            this.state.deferralPopup.lineId === line.id &&
            this.state.deferralPopup.cellIndex === line.columns.indexOf(cell)
        ) {
            this.state.deferralPopup = null;
            return;
        }
        const idx = line.columns.indexOf(cell);
        const pop = cell.deferral_warning_popup_data || {};
        const width = Math.min(352, window.innerWidth - 24);
        const style = [];
        if (ev && ev.currentTarget) {
            const rect = ev.currentTarget.getBoundingClientRect();
            const isSmall = window.innerWidth < 768;
            let left;
            let top;
            if (isSmall) {
                left = Math.min(35, Math.max(8, window.innerWidth - width - 8));
                top = Math.max(8, Math.min(rect.bottom + 8, window.innerHeight - 150));
            } else {
                const rtl = document.documentElement.dir === "rtl";
                const side = rtl ? rect.left - width - 8 : rect.right + 8;
                left = Math.max(8, Math.min(side, window.innerWidth - width - 8));
                top = Math.max(8, Math.min(rect.top, window.innerHeight - 150));
            }
            style.push("position:fixed", `left:${left}px`, `top:${top}px`, `width:${width}px`);
        }
        this.state.deferralPopup = {
            lineId: line.id,
            cellIndex: idx,
            accountId: pop.account_id || line.res_id,
            columnGroupIndex: pop.column_group_index || 0,
            data: pop,
            style: style.join(";"),
        };
    }

    async onViewDeferralWarningItems() {
        const popup = this.state.deferralPopup;
        if (!popup) {
            return;
        }
        this.state.deferralPopup = null;
        const opts = {
            ...this.state.options,
            filter_search_bar: (this.state.searchQuery || "").trim(),
        };
        const act = await this.orm.call(
            "account.report",
            "open_deferred_lines_without_deferral_entry",
            [
                [this.state.reportId],
                opts,
                {
                    account_id: popup.accountId,
                    column_group_index: popup.columnGroupIndex,
                },
            ]
        );
        if (act && act.type !== "ir.actions.act_window_close") {
            await this.actionService.doAction(act);
        }
    }

    async onDismissWarning(warnId) {
        this.state.warnings = this.state.warnings.filter((w) => w.id !== warnId);
        const list = [...(this.state.options.dismissed_warnings || []), warnId];
        this.state.options.dismissed_warnings = list;
        this._saveOptions(this.state.options);
    }

    async onSeeActiveAccrualEntries() {
        if (this.state.activeEntriesAction) {
            await this.actionService.doAction(this.state.activeEntriesAction);
            return;
        }
        const date = this.state.options?.date?.date_to || false;
        const act = await this.orm.call(
            "account.report",
            "get_active_accrual_entries_action",
            [],
            { date }
        );
        if (act) {
            await this.actionService.doAction(act);
        }
    }

    async onToggleLine(line) {
        if (this.state.isLegacyConsolidation) {
            const cur = new Set(this.state.options.unfolded_lines || []);
            if (cur.has(line.id)) {
                cur.delete(line.id);
            } else {
                cur.add(line.id);
            }
            await this.loadReport(this._cloneOptions({ unfolded_lines: [...cur] }));
            return;
        }
        const idx = this.state.lines.findIndex((r) => r.id === line.id);
        if (idx === -1) {
            return;
        }
        if (line.unfolded) {
            this.lineReqSeq.set(line.id, (this.lineReqSeq.get(line.id) || 0) + 1);
            const removed = new Set([line.id]);
            const kept = [];
            for (let i = 0; i < this.state.lines.length; i++) {
                const row = this.state.lines[i];
                if (i === idx) {
                    kept.push({ ...row, unfolded: false });
                } else if (row.parent_id && removed.has(row.parent_id)) {
                    removed.add(row.id);
                } else {
                    kept.push(row);
                }
            }
            this.state.lines = kept;
            this.state.options.unfolded_lines = (this.state.options.unfolded_lines || []).filter((id) => id !== line.id);
            this._saveOptions(this.state.options);
            return;
        }
        const requestSeq = this.dataSeq;
        const token = (this.lineReqSeq.get(line.id) || 0) + 1;
        this.lineReqSeq.set(line.id, token);
        const children = await this.orm.call(
            "account.report",
            "get_expanded_lines",
            [
                [this.state.reportId],
                this.state.options,
                line.id,
                line.groupby || "",
                line.expand_function || null,
                line.progress || null,
                0,
                line.horizontal_split_side || null,
            ]
        );
        if (requestSeq !== this.dataSeq || this.lineReqSeq.get(line.id) !== token) {
            return;
        }
        const next = [...this.state.lines];
        const curIdx = next.findIndex((r) => r.id === line.id);
        if (curIdx === -1 || next[curIdx].unfolded) {
            return;
        }
        next[curIdx] = { ...next[curIdx], unfolded: true };
        next.splice(curIdx + 1, 0, ...children);
        this.state.lines = next;
        const unfolded = new Set(this.state.options.unfolded_lines || []);
        unfolded.add(line.id);
        this.state.options.unfolded_lines = [...unfolded];
        this._saveOptions(this.state.options);
    }

    async onLoadMore(loadMoreRow) {
        const idx = this.state.lines.findIndex((r) => r.id === loadMoreRow.id);
        if (idx === -1) {
            return;
        }
        const requestSeq = this.dataSeq;
        const more = await this.orm.call(
            "account.report",
            "get_expanded_lines",
            [
                [this.state.reportId],
                this.state.options,
                loadMoreRow.parent_id,
                loadMoreRow.groupby || "",
                loadMoreRow.expand_function || null,
                loadMoreRow.progress || null,
                loadMoreRow.offset || 0,
                null,
            ]
        );
        if (requestSeq !== this.dataSeq) {
            return;
        }
        const curIdx = this.state.lines.findIndex((r) => r.id === loadMoreRow.id);
        if (curIdx === -1) {
            return;
        }
        const next = [...this.state.lines];
        next.splice(curIdx, 1, ...more);
        this.state.lines = next;
    }

    async onOpenLineAction(line) {
        if (line.action_id) {
            await this.actionService.doAction(line.action_id);
        }
    }

    async onAuditCell(line, cell) {
        const opts = {
            ...this.state.options,
            filter_search_bar: (this.state.searchQuery || "").trim(),
        };
        const act = await this.orm.call(
            "account.report",
            "action_audit_cell",
            [[this.state.reportId], opts, { ...cell, name: cell.audit_name || line.name }]
        );
        if (act) {
            await this.actionService.doAction(act);
        }
    }

    isEditingCell(lineId, colIdx) {
        return this.state.editingKey === `${lineId}::${colIdx}`;
    }

    startEdit(lineId, colIdx, cell) {
        this.state.editingKey = `${lineId}::${colIdx}`;
        this.state.editingValue = String(cell.no_format ?? 0);
    }

    async onEditKeydown(ev, line, cell) {
        if (ev.key === "Escape") {
            this.state.editingKey = null;
        } else if (ev.key === "Enter") {
            await this.commitEdit(line, cell);
        }
    }

    async commitEdit(_line, cell) {
        if (!this.state.editingKey) {
            return;
        }
        const raw = this.state.editingValue;
        this.state.editingKey = null;
        const parsed = Number(String(raw).replace(/,/g, "").trim());
        if (Number.isNaN(parsed)) {
            return;
        }
        await this.orm.call(
            "account.report",
            "action_modify_manual_value",
            [[this.state.reportId], this.state.options, { ...cell, value: parsed }]
        );
        await this.loadReport(this._cloneOptions());
    }

    async onCycleAuditStatus(line) {
        const cur = line.audit_status || "todo";
        const pool = this.state.options.is_manager ? AUDIT_CYCLE : ["todo", "reviewed", "anomaly"];
        const nextStatus = pool[(pool.indexOf(cur) + 1) % pool.length];
        await this.orm.call("account.report", "action_set_account_audit_status", [], {
            account_id: line.res_id,
            status: nextStatus,
            return_id: this.state.options.return_id || false,
        });
        line.audit_status = nextStatus;
    }

    async onInlinePill(line, pill) {
        if (pill.action === "audit") {
            await this.onAuditCell(line, pill);
            return;
        }
        await this.onCaretAction(line, pill);
    }

    async onCaretAction(_line, opt) {
        this.state.openMenu = null;
        const opts = {
            ...this.state.options,
            filter_search_bar: (this.state.searchQuery || "").trim(),
        };
        const act = await this.orm.call(
            "account.report",
            "dispatch_report_action",
            [[this.state.reportId], opts, opt.action, opt]
        );
        if (act && act.type !== "ir.actions.act_window_close") {
            await this.actionService.doAction(act);
        }
    }

    async onOpenChatter(line) {
        this.state.chatterTarget = { model: line.model, res_id: line.res_id, name: line.name };
        this.state.chatterDraft = "";
        this.state.chatterMessages = await this.orm.call(
            "account.report",
            "get_line_chatter_messages",
            [[this.state.reportId], line.model, line.res_id]
        );
    }

    async onSubmitAnnotation() {
        const target = this.state.chatterTarget;
        const text = (this.state.chatterDraft || "").trim();
        if (!target || !text) {
            return;
        }
        await this.orm.call(
            "account.report",
            "action_post_line_annotation",
            [
                [this.state.reportId],
                target.model,
                target.res_id,
                text,
                this.state.options.date?.date_to || "",
                this.state.chatterIsNote,
            ]
        );
        this.state.chatterDraft = "";
        this.state.chatterMessages = await this.orm.call(
            "account.report",
            "get_line_chatter_messages",
            [[this.state.reportId], target.model, target.res_id]
        );
        await this.loadReport(this._cloneOptions());
    }
}

async function handleReportDownloadAction({ env, action }) {
    const data = action.data || {};
    const form = new FormData();
    form.append("options", data.options || "{}");
    form.append("file_generator", data.file_generator || "export_to_pdf");
    const resp = await fetch("/account_reports", {
        method: "POST",
        body: form,
        credentials: "same-origin",
    });
    if (resp.status === 422) {
        const errPayload = await resp.json();
        const wizId = await env.services.orm.create("account.report.file.download.error.wizard", [
            {
                actionable_errors: errPayload.errors || {},
                file_content: errPayload.file_content || false,
                file_name: errPayload.file_name || false,
                has_danger_actionable_errors: Boolean(errPayload.has_danger),
            },
        ]);
        await env.services.action.doAction({
            type: "ir.actions.act_window",
            name: "Export Validation Issues",
            res_model: "account.report.file.download.error.wizard",
            res_id: wizId[0],
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
        });
        return;
    }
    if (!resp.ok) {
        env.services.notification.add("Report export failed.", { type: "danger" });
        return;
    }
    const blob = await resp.blob();
    const disp = resp.headers.get("Content-Disposition") || "";
    const match = /filename\*?=(?:UTF-8''|")?([^";\n]+)/i.exec(disp);
    const filename = match ? decodeURIComponent(match[1].replace(/"/g, "")) : "report";
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
}

registry.category("actions").add("account_report", AccountReportAction, { force: true });
registry.category("action_handlers").add("ir_actions_account_report_download", handleReportDownloadAction);
