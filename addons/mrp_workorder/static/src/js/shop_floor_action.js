// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    Component,
    markup,
    onMounted,
    onPatched,
    onWillDestroy,
    onWillStart,
    proxy,
    signal,
    usePlugin,
    useProps,
} from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import {
    avatarColorFor,
    employeeAvatarUrl,
    employeeInitials,
    formatDurationMinutes,
    formatLastSeen,
    formatQty,
    formatTimerSeconds,
    isStandalonePwa,
    parseDurationToMinutes,
    sfStorageKey,
    sortOperatorsR3,
} from "./shop_floor_helpers";
import {
    applyStableCardOrder,
    handlePinKeyboardEvent,
    plainTextToHtml,
    stripHtmlToText,
} from "./shop_floor_dialogs";

export class CompleteShopFloorAction extends Component {
    static template = "mrp_workorder.ShopFloorAction";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.barcodePlugin = usePlugin(BarcodePlugin);

        this.desktopTopbarRef = signal.ref();
        this.tabsWrapRef = signal.ref();
        this.pictureInputRef = signal.ref();

        const params = (this.props.action && this.props.action.params) || {};
        const ctx = (this.props.action && this.props.action.context) || {};
        this.launchParams = { ...ctx, ...params };

        this.isStandalone = isStandalonePwa();
        this.cardOrderCache = {};
        this.prevOperatorOrder = [];
        this.prevActiveOperators = new Set();
        this.lastSyncMs = Date.now();
        this._pendingPictureStep = null;
        this._resizeObserver = null;
        this._observedTopbarEl = null;
        this._tickInterval = null;
        this._onWindowResize = () => {
            this._ensureOverflowObserver();
            this._measureOverflow();
        };

        this.state = proxy({
            loading: true,
            showOnboarding: false,
            activeTabId: 0, // 0 = Overview, -1 = My WO, >0 = workcenter_id
            configuredWcIds: [],
            visibleWcCount: 99,
            pinnedWoId: this.launchParams.pinned_workorder_id || null,
            offset: 0,
            loadAll: false,
            nowTick: Date.now(),

            // Filters & Search
            moFilters: {
                pending: false,
                ready: !this.launchParams.clear_ready_filter,
                this_station: false,
            },
            woFilters: {
                ready: true,
                blocked: Boolean(this.launchParams.include_blocked || this.launchParams.search_default_blocked),
                progress: true,
            },
            woFiltersCustomized: Boolean(this.launchParams.include_blocked || this.launchParams.search_default_blocked),
            searchTerms: this.launchParams.search_mo_name
                ? [{ field: "mo", label: "MO", value: String(this.launchParams.search_mo_name) }]
                : [],
            searchDraft: "",
            searchDropdownOpen: false,
            favorites: [],
            favoriteDraft: "",

            // Menus & Drawers
            burgerOpen: false,
            overflowMenuOpen: false,
            mobileTabMenuOpen: false,
            mobileDrawerOpen: false,

            // Data from server
            config: {
                has_workorders: true,
                has_timer: true,
                has_byproducts: false,
                has_lots: false,
                has_uom: true,
                is_regular_user: true,
                is_hr_officer: true,
                card_limit: 40,
                total_mo_count: 0,
                loaded_mo_count: 0,
                show_demo_banner: false,
                can_load_samples: false,
                db_name: "",
                user_id: 0,
                my_wo_count: 0,
            },
            workcenters: [],
            allEmployees: [],
            connectedOperators: [],
            activeOperator: null,
            moCards: [],
            woCards: [],
            validatingIds: {},
            brokenAvatars: {},

            // Active Modal & Modal Payloads
            modal: null,
            selectedOperatorIds: [],
            pinTarget: null,
            pinBuffer: "",
            wcModalMode: "configure", // 'configure' | 'move'
            wcMoveTargetWo: null,
            selectedWcIds: [],
            optionsTargetKind: "wo",
            optionsTarget: null,
            optionsSubmenu: "root",
            proposeChangeType: "update_step",
            instructionData: { note: "", pdfViewerUrl: "" },
            regProd: {
                production_id: false,
                workorder_id: false,
                product_name: "",
                tracking: "none",
                qty_produced: 0,
                qty_target: 1,
                uom_name: "Units",
                readonly_qty: false,
                lot_ids: [],
                available_lots: [],
                lotDraft: "",
            },
            quantData: {
                move_id: false,
                workorder_id: false,
                product_name: "",
                uom_name: "Units",
                quants: [],
                scanDraft: "",
            },
            qtyModal: {
                kind: "move",
                moveId: false,
                moveLineId: false,
                label: "",
                value: "0",
                uom: "Units",
            },
            timeSpent: {
                workorderId: false,
                employeeId: false,
                draft: "0m 00s",
            },
            noteModal: {
                productionId: false,
                draft: "",
            },
            measureModal: {
                workorderId: false,
                checkId: false,
                title: "",
                value: "0.00",
                normUnit: "",
            },
        });

        this._onKeyDown = (ev) => {
            if (this.state.modal === "pin") {
                handlePinKeyboardEvent(ev, {
                    onDigit: (d) => this.onPinDigit(d),
                    onBackspace: () => this.onPinBackspace(),
                    onClear: () => this.onPinClear(),
                    onSubmit: () => this.submitPin(),
                    onClose: () => this.closeModal(),
                });
            } else if (ev.key === "Escape" && this.state.modal) {
                this.closeModal();
            }
        };

        this._onBarcodeScanned = (ev) => {
            const code = ev.detail && ev.detail.barcode;
            if (code) {
                this.onBarcodeScanned(code);
            }
        };

        onWillStart(async () => {
            await this.refreshState({ login: true, initial: true });
        });

        onMounted(() => {
            window.addEventListener("keydown", this._onKeyDown);
            window.addEventListener("resize", this._onWindowResize);
            this.barcodePlugin.bus.addEventListener("barcode_scanned", this._onBarcodeScanned);
            this._tickInterval = window.setInterval(() => {
                this.state.nowTick = Date.now();
            }, 1000);
            this._ensureOverflowObserver();
            this._scheduleMeasureOverflow();
        });

        onPatched(() => {
            this._ensureOverflowObserver();
            if (!this.state.showOnboarding && this.state.config.has_workorders) {
                this._measureOverflow();
            }
        });

        onWillDestroy(() => {
            window.removeEventListener("keydown", this._onKeyDown);
            window.removeEventListener("resize", this._onWindowResize);
            this.barcodePlugin.bus.removeEventListener("barcode_scanned", this._onBarcodeScanned);
            if (this._tickInterval) {
                window.clearInterval(this._tickInterval);
            }
            if (this._resizeObserver) {
                this._resizeObserver.disconnect();
                this._resizeObserver = null;
                this._observedTopbarEl = null;
            }
        });
    }

    // -----------------------------------------------------------------------
    // Computed Getters & Helpers
    // -----------------------------------------------------------------------
    get hasBackHistory() {
        return Boolean(this.launchParams.production_id || this.launchParams.workcenter_id);
    }

    get activeOperator() {
        return this.state.activeOperator;
    }

    get activeOperatorId() {
        return this.state.activeOperator ? this.state.activeOperator.id : false;
    }

    get configuredWorkcenters() {
        const byId = new Map(this.state.workcenters.map((wc) => [wc.id, wc]));
        return this.state.configuredWcIds.map((id) => byId.get(id)).filter(Boolean);
    }

    get visibleConfiguredWorkcenters() {
        const all = this.configuredWorkcenters;
        if (this.state.visibleWcCount >= all.length) {
            return all;
        }
        return all.slice(0, Math.max(0, this.state.visibleWcCount));
    }

    get hiddenConfiguredWorkcenters() {
        const all = this.configuredWorkcenters;
        if (this.state.visibleWcCount >= all.length) {
            return [];
        }
        return all.slice(Math.max(0, this.state.visibleWcCount));
    }

    get hasOverflowTabs() {
        return this.hiddenConfiguredWorkcenters.length > 0 || this.state.visibleWcCount < this.configuredWorkcenters.length;
    }

    get activeTabMeta() {
        if (this.state.activeTabId === 0) {
            return { label: "Overview", count: this.state.moCards.length, colorClass: "", isBlocked: false };
        }
        if (this.state.activeTabId === -1) {
            return { label: "My WO", count: this.state.config.my_wo_count, colorClass: "", isBlocked: false };
        }
        const wc = this.state.workcenters.find((w) => w.id === this.state.activeTabId);
        if (wc) {
            return {
                label: wc.name,
                count: wc.count,
                colorClass: `o_sf_wc_color_${wc.color}`,
                isBlocked: wc.is_blocked,
            };
        }
        return { label: "Overview", count: this.state.moCards.length, colorClass: "", isBlocked: false };
    }

    get sortedConnectedOperators() {
        return this.state.connectedOperators;
    }

    get displayedMoCards() {
        const cacheKey = "overview";
        const ordered = applyStableCardOrder(this.state.moCards, this.cardOrderCache[cacheKey]);
        this.cardOrderCache[cacheKey] = ordered.map((c) => c.id);
        return ordered;
    }

    get displayedWoCards() {
        let filtered = this.state.woCards;
        if (this.state.activeTabId === -1) {
            const ownerId = this.activeOperatorId;
            filtered = ownerId
                ? filtered.filter(
                      (wo) =>
                          wo.assigned_employee_ids.includes(ownerId) ||
                          wo.working_employee_ids.includes(ownerId)
                  )
                : [];
        } else if (this.state.activeTabId > 0) {
            filtered = filtered.filter((wo) => wo.workcenter_id === this.state.activeTabId);
        }
        const cacheKey = `tab_${this.state.activeTabId}`;
        const ordered = applyStableCardOrder(filtered, this.cardOrderCache[cacheKey], this.state.pinnedWoId);
        this.cardOrderCache[cacheKey] = ordered.map((c) => c.id);
        return ordered;
    }

    get activeMoFilterLabel() {
        const labels = [];
        if (this.state.moFilters.pending) labels.push("MO Pending");
        if (this.state.moFilters.ready) labels.push("MO Ready");
        if (this.state.moFilters.this_station) labels.push("This Station");
        return labels.join(" or ");
    }

    get activeWoFilterLabel() {
        const labels = [];
        if (this.state.woFilters.ready) labels.push("To Do");
        if (this.state.woFilters.blocked) labels.push("Blocked");
        if (this.state.woFilters.progress) labels.push("In Progress");
        return labels.join(" or ");
    }

    get showWoFacetChip() {
        if (!this.state.config.has_workorders) {
            return false;
        }
        return Boolean(this.state.woFiltersCustomized && this.activeWoFilterLabel);
    }

    get showPager() {
        return !this.state.loadAll && this.state.config.total_mo_count > this.state.config.card_limit;
    }

    get pagerLabel() {
        const total = this.state.config.total_mo_count;
        const start = total ? this.state.offset + 1 : 0;
        const end = Math.min(total, this.state.offset + this.state.config.card_limit);
        return `${start}-${end} / ${total}`;
    }

    get optionsModalTitle() {
        const map = {
            root: "Options",
            routing: "Modify Routing",
            instructions: "Update Instructions",
            steps: "Add/Modify Step",
            pick_step: "Select Step",
        };
        return map[this.state.optionsSubmenu] || "Options";
    }

    get timeSpentPreview() {
        const mins = parseDurationToMinutes(this.state.timeSpent.draft);
        if (mins === null) {
            return null;
        }
        return formatDurationMinutes(mins);
    }

    avatarColor(empId) {
        return avatarColorFor(empId);
    }

    avatarUrl(empId) {
        return employeeAvatarUrl(empId);
    }

    initials(name) {
        return employeeInitials(name);
    }

    onAvatarError(empId) {
        this.state.brokenAvatars[empId] = true;
    }

    asMarkup(html) {
        return markup(html || "");
    }

    fmtQty(val) {
        return formatQty(val);
    }

    fmtTwoDec(val) {
        return Number(val || 0).toFixed(2);
    }

    formatMoQuantity(mo) {
        if (mo.qty_producing && mo.qty_producing !== mo.product_qty) {
            return `${formatQty(mo.qty_producing)} / ${formatQty(mo.product_qty)} ${mo.uom_name}`;
        }
        return `${formatQty(mo.product_qty)} ${mo.uom_name}`;
    }

    formatWoQuantity(wo) {
        if (wo.qty_produced && wo.qty_produced !== wo.qty_to_produce) {
            return `${formatQty(wo.qty_produced)} / ${formatQty(wo.qty_to_produce)} ${wo.uom_name}`;
        }
        return `${formatQty(wo.qty_to_produce)} ${wo.uom_name}`;
    }

    formatMoveQtyText(mv) {
        if (mv.qty_done > 0 && mv.qty_done !== mv.qty_expected) {
            return `${formatQty(mv.qty_done)} / ${formatQty(mv.qty_expected)}`;
        }
        return formatQty(mv.qty_done > 0 ? mv.qty_done : mv.qty_expected);
    }

    moveQtyTone(mv) {
        if (mv.qty_done > mv.qty_expected && mv.qty_expected > 0) {
            return "o_sf_qty_over";
        }
        if (mv.qty_done > 0 && mv.qty_done < mv.qty_expected) {
            return "o_sf_qty_warn";
        }
        return "";
    }

    formatMoveLineLabel(ml) {
        if (ml.location_name && ml.lot_name) {
            return `${ml.location_name} / ${ml.lot_name}`;
        }
        return ml.lot_name || ml.location_name || "Stock";
    }

    liveWoSeconds(wo) {
        const base = Number(wo.elapsed_seconds || 0);
        if (!wo.open_timers_count) {
            return base;
        }
        const deltaSec = Math.max(0, (this.state.nowTick - this.lastSyncMs) / 1000);
        return base + wo.open_timers_count * deltaSec;
    }

    formatWoTimer(wo) {
        return formatTimerSeconds(this.liveWoSeconds(wo));
    }

    liveOperatorMinutes(ewc) {
        const deltaMin = ewc.ongoing
            ? ((this.state.nowTick - this.lastSyncMs) / 60000) * (ewc.open_count || 1)
            : 0;
        const mins = Math.max(1, Math.round(Number(ewc.duration || 0) + deltaMin));
        return `${mins}'`;
    }

    operatorInactiveLabel(emp) {
        return formatLastSeen(emp.last_active, this.state.nowTick);
    }

    isMoCardDisabled(mo) {
        return Boolean(this.state.validatingIds[`mo_${mo.id}`]);
    }

    isWoCardDisabled(wo) {
        if (this.state.validatingIds[`wo_${wo.id}`]) {
            return true;
        }
        if (this.state.config.has_workorders && !this.activeOperatorId) {
            return true;
        }
        if (!wo.is_allowed) {
            return true;
        }
        return false;
    }

    isWoFinishPrimary(wo) {
        if (!wo.is_owner_working) {
            return false;
        }
        if (wo.is_last_unfinished_wo && wo.auto_close && wo.product_tracking !== "none" && !wo.has_finished_lot) {
            return false;
        }
        return true;
    }

    // -----------------------------------------------------------------------
    // Local Storage Persistence & Overflow Measurement
    // -----------------------------------------------------------------------
    _storageKey(suffix) {
        return sfStorageKey(this.state.config.db_name, this.state.config.user_id, suffix);
    }

    _loadBrowserPrefs(workcenters) {
        const validIds = new Set(workcenters.map((w) => w.id));
        const rawWcs = window.localStorage.getItem(this._storageKey("wcs"));
        const rawTab = window.localStorage.getItem(this._storageKey("active_tab"));
        const rawFavs = window.localStorage.getItem(this._storageKey("favorites"));

        if (rawFavs) {
            try {
                this.state.favorites = JSON.parse(rawFavs) || [];
            } catch {
                this.state.favorites = [];
            }
        }

        const launchedDirectly = Boolean(
            this.launchParams.workcenter_id !== undefined || this.launchParams.production_id
        );

        if (rawWcs === null && !launchedDirectly && this.state.config.has_workorders) {
            this.state.showOnboarding = true;
            this.state.configuredWcIds = [];
        } else {
            this.state.showOnboarding = false;
            let parsedWcs = [];
            if (rawWcs !== null) {
                try {
                    parsedWcs = (JSON.parse(rawWcs) || []).map(Number).filter((id) => validIds.has(id));
                } catch {
                    parsedWcs = [];
                }
            }
            if (this.launchParams.workcenter_id && validIds.has(Number(this.launchParams.workcenter_id))) {
                const targetWc = Number(this.launchParams.workcenter_id);
                if (!parsedWcs.includes(targetWc)) {
                    parsedWcs.push(targetWc);
                }
                this.state.activeTabId = targetWc;
            } else if (this.launchParams.workcenter_id === 0 || this.launchParams.production_id) {
                this.state.activeTabId = 0;
            } else if (rawTab !== null) {
                const savedTab = Number(rawTab);
                if (savedTab === 0 || savedTab === -1 || parsedWcs.includes(savedTab)) {
                    this.state.activeTabId = savedTab;
                } else {
                    this.state.activeTabId = 0;
                }
            }
            this.state.configuredWcIds = parsedWcs;
        }
    }

    _saveConfiguredWorkcenters(ids) {
        this.state.configuredWcIds = [...ids];
        window.localStorage.setItem(this._storageKey("wcs"), JSON.stringify(ids));
    }

    _saveActiveTab(tabId) {
        window.localStorage.setItem(this._storageKey("active_tab"), String(tabId));
    }

    _ensureOverflowObserver() {
        const topbar = this.desktopTopbarRef();
        if (!topbar || typeof ResizeObserver === "undefined") {
            if (this._resizeObserver) {
                this._resizeObserver.disconnect();
                this._resizeObserver = null;
                this._observedTopbarEl = null;
            }
            return;
        }
        if (this._observedTopbarEl === topbar && this._resizeObserver) {
            return;
        }
        if (this._resizeObserver) {
            this._resizeObserver.disconnect();
        }
        this._observedTopbarEl = topbar;
        this._resizeObserver = new ResizeObserver(() => this._measureOverflow());
        this._resizeObserver.observe(topbar);
    }

    _scheduleMeasureOverflow() {
        window.requestAnimationFrame(() => {
            this._ensureOverflowObserver();
            this._measureOverflow();
        });
    }

    _measureOverflow() {
        const topbar = this.desktopTopbarRef();
        if (!topbar || this.state.showOnboarding || !this.state.config.has_workorders) {
            return;
        }
        const totalW = topbar.clientWidth;
        if (!totalW || totalW < 768) {
            return;
        }
        // Reserve space for Overview, My WO, divider, Add/+, search bar, optional pager, burger menu
        const rightReserve = (this.showPager ? 490 : 416) + (this.hasBackHistory ? 48 : 0);
        const fixedTabsReserve = 245;
        let available = totalW - rightReserve - fixedTabsReserve;
        const wcs = this.configuredWorkcenters;
        let fit = 0;
        for (const wc of wcs) {
            const estWidth = Math.max(96, wc.name.length * 8.5 + 62);
            if (available - estWidth >= 66) {
                available -= estWidth;
                fit += 1;
            } else {
                break;
            }
        }
        // If all tabs fit, verify the 'Add' button (~64px) also fits; otherwise pull last tab into '+'
        if (fit === wcs.length && available < 58 && fit > 0) {
            fit -= 1;
        }
        if (this.state.visibleWcCount !== fit) {
            this.state.visibleWcCount = fit;
        }
    }

    // -----------------------------------------------------------------------
    // Server Data Loading
    // -----------------------------------------------------------------------
    async refreshState({ login = false, initial = false } = {}) {
        const res = await rpc("/mrp_workorder/shop_floor/state", {
            search_terms: this.state.searchTerms,
            mo_filters: this.state.moFilters,
            wo_filters: this.state.woFilters,
            configured_wc_ids: this.state.configuredWcIds,
            offset: this.state.offset,
            limit: this.state.config.card_limit || 40,
            load_all: this.state.loadAll,
            login,
        });
        this.lastSyncMs = Date.now();
        this.state.nowTick = this.lastSyncMs;
        this.state.config = res.config;
        this.state.workcenters = res.workcenters || [];
        this.state.moCards = res.mo_cards || [];
        this.state.woCards = res.wo_cards || [];

        const empPayload = res.employees || {};
        this.state.allEmployees = empPayload.all || [];
        this.state.activeOperator = empPayload.admin || null;

        const sortedOps = sortOperatorsR3(
            empPayload.connected || [],
            this.prevOperatorOrder,
            this.prevActiveOperators
        );
        this.prevOperatorOrder = sortedOps.map((e) => e.id);
        this.prevActiveOperators = new Set(
            sortedOps.filter((e) => (e.workcenters || []).length > 0).map((e) => e.id)
        );
        this.state.connectedOperators = sortedOps;

        if (initial) {
            this._loadBrowserPrefs(this.state.workcenters);
        } else {
            // Drop any workcenter deleted on server
            const validIds = new Set(this.state.workcenters.map((w) => w.id));
            const cleaned = this.state.configuredWcIds.filter((id) => validIds.has(id));
            if (cleaned.length !== this.state.configuredWcIds.length) {
                this._saveConfiguredWorkcenters(cleaned);
            }
        }

        this.state.loading = false;
        this._scheduleMeasureOverflow();
    }

    // -----------------------------------------------------------------------
    // Navigation, Tabs, Search, Pager & Menus
    // -----------------------------------------------------------------------
    onRootClick() {
        this.state.burgerOpen = false;
        this.state.overflowMenuOpen = false;
        this.state.mobileTabMenuOpen = false;
        this.state.searchDropdownOpen = false;
    }

    toggleBurgerMenu() {
        this.state.burgerOpen = !this.state.burgerOpen;
        this.state.overflowMenuOpen = false;
        this.state.searchDropdownOpen = false;
    }

    /** Close any open menu/dropdown before the selected item opens a backend action (R17). */
    _closeMenuBeforeAction() {
        this.state.burgerOpen = false;
        this.state.overflowMenuOpen = false;
        this.state.mobileTabMenuOpen = false;
        this.state.searchDropdownOpen = false;
    }

    toggleOverflowMenu() {
        this.state.overflowMenuOpen = !this.state.overflowMenuOpen;
        this.state.burgerOpen = false;
    }

    toggleMobileTabMenu() {
        this.state.mobileTabMenuOpen = !this.state.mobileTabMenuOpen;
    }

    toggleMobileDrawer() {
        this.state.mobileDrawerOpen = !this.state.mobileDrawerOpen;
    }

    closeMobileDrawer() {
        this.state.mobileDrawerOpen = false;
    }

    selectTab(tabId, pinnedWoId = null) {
        this.state.activeTabId = tabId;
        this.state.pinnedWoId = pinnedWoId;
        this.cardOrderCache = {};
        this.state.overflowMenuOpen = false;
        this.state.mobileTabMenuOpen = false;
        this._saveActiveTab(tabId);
    }

    jumpToWorkorder(wrow) {
        if (!this.state.configuredWcIds.includes(wrow.workcenter_id)) {
            this._saveConfiguredWorkcenters([...this.state.configuredWcIds, wrow.workcenter_id]);
        }
        this.selectTab(wrow.workcenter_id, wrow.id);
        this._scheduleMeasureOverflow();
    }

    async onReloadData() {
        this.state.burgerOpen = false;
        this.cardOrderCache = {};
        this.state.pinnedWoId = null;
        await this.refreshState();
    }

    onInstallPwa() {
        this.state.burgerOpen = false;
        window.open("/scoped_app?app_id=mrp_workorder&path=shop-floor", "_blank");
    }

    onBackClick() {
        window.history.back();
    }

    onCloseShopFloor() {
        this._closeMenuBeforeAction();
        this.action.doAction("menu");
    }

    async onPrevPage() {
        this.state.offset = Math.max(0, this.state.offset - this.state.config.card_limit);
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async onNextPage() {
        this.state.offset += this.state.config.card_limit;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async onLoadAllOrders() {
        this.state.loadAll = true;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async onLoadSamples() {
        try {
            const res = await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "load_samples",
            });
            if (res.workcenter_id && !this.state.configuredWcIds.includes(res.workcenter_id)) {
                this._saveConfiguredWorkcenters([...this.state.configuredWcIds, res.workcenter_id]);
            }
            this.state.showOnboarding = false;
            this.cardOrderCache = {};
            await this.refreshState();
            this.notification.add("Sample manufacturing order loaded.", { type: "success" });
        } catch (err) {
            this._notifyError(err);
        }
    }

    // Search & Filters
    openSearchDropdown() {
        this.state.searchDropdownOpen = true;
        this.state.burgerOpen = false;
        this.state.overflowMenuOpen = false;
    }

    onSearchInput(ev) {
        this.state.searchDraft = ev.target.value;
        this.state.searchDropdownOpen = true;
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter" && this.state.searchDraft.trim()) {
            ev.preventDefault();
            this.commitSearchTerm("all", "Search");
        } else if (ev.key === "Escape") {
            this.state.searchDropdownOpen = false;
        }
    }

    async commitSearchTerm(field, label) {
        const val = this.state.searchDraft.trim();
        if (!val) {
            return;
        }
        this.state.searchTerms = [...this.state.searchTerms, { field, label, value: val }];
        this.state.searchDraft = "";
        this.state.searchDropdownOpen = false;
        this.state.offset = 0;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async removeSearchTerm(index) {
        this.state.searchTerms = this.state.searchTerms.filter((_, i) => i !== index);
        this.state.offset = 0;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async toggleMoFilter(key) {
        this.state.moFilters[key] = !this.state.moFilters[key];
        this.state.offset = 0;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async clearMoFilters() {
        this.state.moFilters = { pending: false, ready: false, this_station: false };
        this.state.offset = 0;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async toggleWoFilter(key) {
        this.state.woFilters[key] = !this.state.woFilters[key];
        this.state.woFiltersCustomized = true;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    async clearWoFilters() {
        this.state.woFilters = { ready: false, blocked: false, progress: false };
        this.state.woFiltersCustomized = false;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    saveFavorite() {
        const name = this.state.favoriteDraft.trim();
        if (!name) {
            return;
        }
        const fav = {
            id: Date.now(),
            name,
            moFilters: { ...this.state.moFilters },
            woFilters: { ...this.state.woFilters },
            searchTerms: [...this.state.searchTerms],
        };
        this.state.favorites = [...this.state.favorites, fav];
        this.state.favoriteDraft = "";
        window.localStorage.setItem(this._storageKey("favorites"), JSON.stringify(this.state.favorites));
    }

    async applyFavorite(fav) {
        this.state.moFilters = { ...fav.moFilters };
        this.state.woFilters = { ...fav.woFilters };
        this.state.woFiltersCustomized = true;
        this.state.searchTerms = [...(fav.searchTerms || [])];
        this.state.searchDropdownOpen = false;
        this.state.offset = 0;
        this.cardOrderCache = {};
        await this.refreshState();
    }

    deleteFavorite(favId) {
        this.state.favorites = this.state.favorites.filter((f) => f.id !== favId);
        window.localStorage.setItem(this._storageKey("favorites"), JSON.stringify(this.state.favorites));
    }

    // -----------------------------------------------------------------------
    // Operator Sidebar, Select Operators & PIN Auth
    // -----------------------------------------------------------------------
    async onOperatorClick(emp) {
        if (this.activeOperatorId === emp.id) {
            await this.orm.call("hr.employee", "remove_session_owner", []);
            await this.refreshState();
            return;
        }
        if (emp.has_pin) {
            this.state.pinTarget = emp;
            this.state.pinBuffer = "";
            this.state.modal = "pin";
            return;
        }
        const ok = await this.orm.call("hr.employee", "login", [[emp.id], false, true]);
        if (ok) {
            await this.refreshState();
        }
    }

    openSelectOperators() {
        this.state.selectedOperatorIds = this.state.connectedOperators.map((e) => e.id);
        this.state.mobileDrawerOpen = false;
        this.state.modal = "select_operators";
    }

    toggleOperatorSelection(empId) {
        if (this.state.selectedOperatorIds.includes(empId)) {
            this.state.selectedOperatorIds = this.state.selectedOperatorIds.filter((id) => id !== empId);
        } else {
            this.state.selectedOperatorIds = [...this.state.selectedOperatorIds, empId];
        }
    }

    async confirmSelectOperators() {
        const selectedIds = [...this.state.selectedOperatorIds];
        this.closeModal();
        await this.orm.call("hr.employee", "set_employees_connected", [selectedIds]);
        await this.refreshState();
    }

    openCreateEmployee() {
        this._closeMenuBeforeAction();
        this.closeModal();
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: "Create Employee",
                res_model: "hr.employee",
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.refreshState() }
        );
    }

    onPinDigit(digit) {
        if (this.state.pinBuffer.length < 16) {
            this.state.pinBuffer += digit;
        }
    }

    onPinBackspace() {
        this.state.pinBuffer = this.state.pinBuffer.slice(0, -1);
    }

    onPinClear() {
        this.state.pinBuffer = "";
    }

    async submitPin() {
        const target = this.state.pinTarget;
        if (!target) {
            return;
        }
        const ok = await this.orm.call("hr.employee", "login", [[target.id], this.state.pinBuffer, true]);
        if (!ok) {
            this.state.pinBuffer = "";
            this.notification.add("Incorrect operator PIN. Please try again.", { type: "danger" });
            return;
        }
        this.closeModal();
        await this.refreshState();
    }

    // -----------------------------------------------------------------------
    // Select Work Centers (Onboarding, Top Bar Add, and Move WO)
    // -----------------------------------------------------------------------
    openSelectWorkcenters() {
        this.state.overflowMenuOpen = false;
        this.state.mobileTabMenuOpen = false;
        this.state.wcModalMode = "configure";
        this.state.wcMoveTargetWo = null;
        this.state.selectedWcIds = [...this.state.configuredWcIds];
        this.state.modal = "select_workcenters";
    }

    toggleWcSelection(wcId) {
        if (this.state.wcModalMode === "move") {
            this.state.selectedWcIds = [wcId];
            return;
        }
        if (this.state.selectedWcIds.includes(wcId)) {
            this.state.selectedWcIds = this.state.selectedWcIds.filter((id) => id !== wcId);
        } else {
            this.state.selectedWcIds = [...this.state.selectedWcIds, wcId];
        }
    }

    async confirmSelectWorkcenters() {
        if (this.state.wcModalMode === "move" && this.state.wcMoveTargetWo) {
            const targetWcId = this.state.selectedWcIds[0];
            if (!targetWcId) {
                return;
            }
            const woId = this.state.wcMoveTargetWo.id;
            this.closeModal();
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "move_workorder_workcenter",
                payload: { workorder_id: woId, workcenter_id: targetWcId },
            });
            await this.refreshState();
            return;
        }
        this._saveConfiguredWorkcenters(this.state.selectedWcIds);
        this.state.showOnboarding = false;
        if (
            this.state.activeTabId > 0 &&
            !this.state.configuredWcIds.includes(this.state.activeTabId)
        ) {
            this.state.activeTabId = 0;
            this._saveActiveTab(0);
        }
        this.closeModal();
        await this.refreshState();
        this._scheduleMeasureOverflow();
    }

    async onCreateNewWorkcenter() {
        this.closeModal();
        await this.orm.call("mrp.workcenter", "action_enable_routings", []);
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: "New Work Center",
                res_model: "mrp.workcenter",
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.refreshState() }
        );
    }

    onConfigureLater() {
        this._saveConfiguredWorkcenters([]);
        this.state.showOnboarding = false;
        this.closeModal();
    }

    // -----------------------------------------------------------------------
    // Work Order Execution, Steps, Moves & Production Completion
    // -----------------------------------------------------------------------
    async onToggleStartPause(wo) {
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "toggle_start_pause",
                payload: { workorder_id: wo.id },
            });
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    /** Check record of a work-order step row: the row's own check record (R18). */
    stepCheckRecord(step) {
        return step && step.id ? step : null;
    }

    /** Check record attached to a stock-move row: the move's own check record, else null. */
    moveCheckRecord(mv, woId = null) {
        if (!mv) {
            return null;
        }
        if (mv.check_id) {
            for (const wo of this.state.woCards || []) {
                if (woId && wo.id !== woId) {
                    continue;
                }
                const hit = (wo.steps || []).find((step) => step.id === mv.check_id);
                if (hit) {
                    return hit;
                }
            }
            for (const mo of this.state.moCards || []) {
                const step = (mo.steps || []).find((s) => s.id === mv.check_id);
                if (step) {
                    return step;
                }
            }
            return { id: mv.check_id };
        }
        for (const wo of this.state.woCards || []) {
            if (woId && wo.id !== woId) {
                continue;
            }
            const hit = (wo.steps || []).find((step) => step.move && step.move.id === mv.id);
            if (hit) {
                return hit;
            }
        }
        return null;
    }

    /** Resolve the check record for any step row: work-order row or move row (R18). */
    getStepCheckRecord(row, woId = null) {
        if (!row) {
            return null;
        }
        if (row.test_type || row.quality_state !== undefined) {
            return this.stepCheckRecord(row);
        }
        return this.moveCheckRecord(row, woId);
    }

    async onStepAction(wo, step) {
        try {
            if (step.test_type === "register_production") {
                await this.openRegisterProduction(wo.production_id, wo.id);
                return;
            }
            if (step.test_type === "picture") {
                this._pendingPictureStep = { wo, step };
                const inputEl = this.pictureInputRef();
                if (inputEl) {
                    inputEl.value = "";
                    inputEl.click();
                }
                return;
            }
            if (step.test_type === "print_product_label" || step.test_type === "print_lot_label") {
                const res = await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "step_print",
                    payload: { check_id: step.id },
                });
                if (res && res.action) {
                    await this.action.doAction(res.action);
                }
                await this.refreshState();
                return;
            }
            if (
                (step.test_type === "register_consumed_materials" || step.test_type === "register_byproducts") &&
                step.move
            ) {
                await this.onMoveAction(step.move, wo.id, step);
                return;
            }
            if (await this.onCustomStepAction(wo, step, this.getStepCheckRecord(step))) {
                return;
            }
            // Instructions step: pass or undo
            if (step.quality_state === "pass") {
                await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "step_undo",
                    payload: { check_id: step.id },
                });
            } else {
                await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "step_pass",
                    payload: { check_id: step.id },
                });
            }
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onPictureFileSelected(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file || !this._pendingPictureStep) {
            return;
        }
        const { step } = this._pendingPictureStep;
        this._pendingPictureStep = null;
        const reader = new FileReader();
        reader.onload = async () => {
            try {
                await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "step_upload_picture",
                    payload: { check_id: step.id, picture: reader.result },
                });
                await this.refreshState();
            } catch (err) {
                this._notifyError(err);
            }
        };
        reader.readAsDataURL(file);
    }

    async onMoveAction(mv, woId, step = null) {
        try {
            const checkRecord = step
                ? this.stepCheckRecord(step)
                : this.moveCheckRecord(mv, woId);
            if (await this.onCustomMoveAction(mv, woId, checkRecord)) {
                return;
            }
            if (mv.is_tracked) {
                if (mv.has_reserved_unpicked) {
                    await rpc("/mrp_workorder/shop_floor/action", {
                        action_name: "move_pass",
                        payload: { move_id: mv.id },
                    });
                    await this.refreshState();
                    return;
                }
                await this.openSelectQuantModal(mv.id, woId);
                return;
            }
            // Untracked move: Undo if completed/picked, else open Quantity modal
            const isCompleted = step ? step.quality_state === "pass" : mv.picked;
            if (isCompleted) {
                await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "move_undo",
                    payload: { move_id: mv.id },
                });
                await this.refreshState();
                return;
            }
            this.openQuantityModal({ kind: "move", move: mv });
        } catch (err) {
            this._notifyError(err);
        }
    }

    async openSelectQuantModal(moveId, workorderId) {
        const res = await rpc("/mrp_workorder/shop_floor/action", {
            action_name: "list_quants_for_move",
            payload: { move_id: moveId },
        });
        this.state.quantData = {
            move_id: moveId,
            workorder_id: workorderId || false,
            product_name: res.product_name,
            uom_name: res.uom_name,
            quants: res.quants || [],
            scanDraft: "",
        };
        this.state.modal = "select_quant";
    }

    async onPickQuant(q) {
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "move_add_from_quant",
                payload: {
                    move_id: this.state.quantData.move_id,
                    quant_id: q.id,
                    workorder_id: this.state.quantData.workorder_id,
                },
            });
            this.closeModal();
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onScanQuantManual() {
        const code = (this.state.quantData.scanDraft || "").trim();
        if (!code) {
            return;
        }
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "move_scan_lot",
                payload: { move_id: this.state.quantData.move_id, barcode: code },
            });
            this.closeModal();
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    openQuantityModal({ kind, move, moveLine }) {
        if (kind === "move_line") {
            this.state.qtyModal = {
                kind: "move_line",
                moveId: move.id,
                moveLineId: moveLine.id,
                label: this.formatMoveLineLabel(moveLine),
                value: String(moveLine.quantity ?? 0),
                uom: moveLine.uom_name || move.uom_name,
            };
        } else {
            this.state.qtyModal = {
                kind: "move",
                moveId: move.id,
                moveLineId: false,
                label: move.product_name,
                value: String(move.qty_done > 0 ? move.qty_done : move.qty_expected),
                uom: move.uom_name,
            };
        }
        this.state.modal = "quantity";
    }

    async onApplyQuantityModal() {
        try {
            if (this.state.qtyModal.kind === "move_line") {
                await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "move_line_apply",
                    payload: {
                        move_line_id: this.state.qtyModal.moveLineId,
                        quantity: Number(this.state.qtyModal.value || 0),
                    },
                });
            } else {
                await rpc("/mrp_workorder/shop_floor/action", {
                    action_name: "move_set_quantity",
                    payload: {
                        move_id: this.state.qtyModal.moveId,
                        quantity: Number(this.state.qtyModal.value || 0),
                    },
                });
            }
            this.closeModal();
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onRemoveMoveLineModal() {
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "move_line_remove",
                payload: { move_line_id: this.state.qtyModal.moveLineId },
            });
            this.closeModal();
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    openInstructionsModal(step) {
        const pdfUrl = step.has_worksheet
            ? `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(step.worksheet_url)}`
            : "";
        this.state.instructionData = {
            note: step.note || "",
            pdfViewerUrl: pdfUrl,
        };
        this.state.modal = "instructions";
    }

    async openRegisterProduction(productionId, workorderId = false) {
        try {
            const res = await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "register_production_info",
                payload: { production_id: productionId, workorder_id: workorderId },
            });
            if (res.bulk_serial_action) {
                this.closeModal();
                await this.action.doAction(res.bulk_serial_action, {
                    onClose: () => this.refreshState(),
                });
                return;
            }
            this.state.regProd = {
                production_id: res.production_id,
                workorder_id: res.workorder_id,
                product_name: res.product_name,
                tracking: res.tracking,
                qty_produced: Number(res.qty_produced || 0).toFixed(2),
                qty_target: res.qty_target,
                uom_name: res.uom_name,
                readonly_qty: res.readonly_qty,
                lot_ids: res.lot_ids || [],
                available_lots: res.available_lots || [],
                lotDraft: "",
            };
            this.state.modal = "register_production";
        } catch (err) {
            this._notifyError(err);
        }
    }

    removeRegLot(lotId) {
        this.state.regProd.lot_ids = this.state.regProd.lot_ids.filter((l) => l.id !== lotId);
    }

    onRegLotKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onRegLotEnter();
        }
    }

    onScanQuantKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onScanQuantManual();
        }
    }

    onQtyModalKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onApplyQuantityModal();
        }
    }

    onTimeSpentKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onSaveTimeSpent();
        }
    }

    onRegLotEnter() {
        const draft = (this.state.regProd.lotDraft || "").trim();
        if (!draft) {
            return;
        }
        const match = this.state.regProd.available_lots.find((l) => l.name === draft);
        if (match && !this.state.regProd.lot_ids.some((l) => l.id === match.id)) {
            this.state.regProd.lot_ids = [...this.state.regProd.lot_ids, match];
            this.state.regProd.lotDraft = "";
        }
    }

    async onGenerateLot() {
        try {
            const res = await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "register_production_generate_lot",
                payload: {
                    production_id: this.state.regProd.production_id,
                    workorder_id: this.state.regProd.workorder_id,
                },
            });
            this.state.regProd.lot_ids = res.lot_ids || [];
            if (res.qty_produced !== undefined) {
                this.state.regProd.qty_produced = Number(res.qty_produced).toFixed(2);
            }
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onClearLot() {
        try {
            const res = await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "register_production_clear_lot",
                payload: {
                    production_id: this.state.regProd.production_id,
                    workorder_id: this.state.regProd.workorder_id,
                },
            });
            this.state.regProd.lot_ids = res.lot_ids || [];
            this.state.regProd.qty_produced = "0.00";
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onValidateRegisterProduction() {
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "register_production_validate",
                payload: {
                    production_id: this.state.regProd.production_id,
                    workorder_id: this.state.regProd.workorder_id,
                    qty_produced: Number(this.state.regProd.qty_produced || 0),
                    lot_ids: this.state.regProd.lot_ids.map((l) => l.id),
                    new_lot_name: (this.state.regProd.lotDraft || "").trim(),
                },
            });
            this.closeModal();
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onFinishWo(wo) {
        const key = `wo_${wo.id}`;
        this.state.validatingIds[key] = true;
        try {
            const res = await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "finish_workorder",
                payload: {
                    workorder_id: wo.id,
                    close_mo: Boolean(wo.is_last_unfinished_wo && wo.auto_close),
                },
            });
            if (
                res &&
                res.action &&
                (res.action.target === "new" || res.action.type === "ir.actions.report")
            ) {
                await this.action.doAction(res.action, {
                    onClose: () => this.refreshState(),
                });
            } else {
                await this.refreshState();
            }
        } catch (err) {
            this._notifyError(err);
        } finally {
            delete this.state.validatingIds[key];
        }
    }

    async onProduceMo(mo) {
        const key = `mo_${mo.id}`;
        this.state.validatingIds[key] = true;
        try {
            const res = await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "produce_mo",
                payload: { production_id: mo.id },
            });
            if (
                res &&
                res.action &&
                (res.action.target === "new" || res.action.type === "ir.actions.report")
            ) {
                await this.action.doAction(res.action, {
                    onClose: () => this.refreshState(),
                });
            } else {
                await this.refreshState();
            }
        } catch (err) {
            this._notifyError(err);
        } finally {
            delete this.state.validatingIds[key];
        }
    }

    // -----------------------------------------------------------------------
    // Notes Box & Card Options (⋮) Actions
    // -----------------------------------------------------------------------
    onNoteBoxClick(ev, productionId, noteHtml) {
        const link = ev.target && ev.target.closest ? ev.target.closest("a") : null;
        if (link && link.href) {
            ev.stopPropagation();
            link.setAttribute("target", "_blank");
            link.setAttribute("rel", "noopener");
            return;
        }
        this.state.noteModal = {
            productionId,
            draft: stripHtmlToText(noteHtml),
        };
        this.state.modal = "note";
    }

    async onSaveNoteModal() {
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "save_mo_note",
                payload: {
                    production_id: this.state.noteModal.productionId,
                    note: plainTextToHtml(this.state.noteModal.draft),
                },
            });
            this.closeModal();
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    openCardOptions(kind, target) {
        this.state.optionsTargetKind = kind;
        this.state.optionsTarget = target;
        this.state.optionsSubmenu = "root";
        this.state.modal = "options";
    }

    onOptionsBack() {
        if (this.state.optionsSubmenu === "pick_step") {
            this.state.optionsSubmenu = "steps";
        } else if (this.state.optionsSubmenu === "steps") {
            this.state.optionsSubmenu = "instructions";
        } else {
            this.state.optionsSubmenu = "root";
        }
    }

    _optProductionId() {
        return this.state.optionsTargetKind === "wo"
            ? this.state.optionsTarget.production_id
            : this.state.optionsTarget.id;
    }

    async onOptRegisterProduction() {
        const prodId = this._optProductionId();
        const woId = this.state.optionsTargetKind === "wo" ? this.state.optionsTarget.id : false;
        await this.openRegisterProduction(prodId, woId);
    }

    async onOptScrap() {
        const prodId = this._optProductionId();
        this.closeModal();
        const scrapDomain = [
            "&",
            "&",
            "|",
            ["raw_material_production_id", "=", prodId],
            ["production_id", "=", prodId],
            ["is_scrap", "=", true],
            ["state", "=", "done"],
        ];
        const beforeScrapIds = await this.orm.search("stock.move", scrapDomain);
        const action = await this.orm.call("mrp.production", "action_scrap", [[prodId]]);
        await this.action.doAction(action, {
            onClose: async () => {
                const afterScrapIds = await this.orm.search("stock.move", scrapDomain);
                if (afterScrapIds.some((id) => !beforeScrapIds.includes(id))) {
                    this.notification.add("Scrap order validated.", { type: "success" });
                }
                await this.refreshState();
            },
        });
    }

    async onOptAddComponent() {
        const prodId = this._optProductionId();
        this.closeModal();
        const action = await this.orm.call("mrp.production", "action_add_component", [[prodId]]);
        await this.action.doAction(action, { onClose: () => this.refreshState() });
    }

    async onOptAddByproduct() {
        const prodId = this._optProductionId();
        this.closeModal();
        const action = await this.orm.call("mrp.production", "action_add_byproduct", [[prodId]]);
        await this.action.doAction(action, { onClose: () => this.refreshState() });
    }

    async onOptAddWorkorder() {
        const prodId = this._optProductionId();
        this.closeModal();
        const action = await this.orm.call("mrp.production", "action_add_workorder", [[prodId]]);
        await this.action.doAction(action, { onClose: () => this.refreshState() });
    }

    onOptMoveWorkcenter() {
        const wo = this.state.optionsTarget;
        this.state.wcModalMode = "move";
        this.state.wcMoveTargetWo = wo;
        this.state.selectedWcIds = [];
        this.state.modal = "select_workcenters";
    }

    async onOptOpenMo() {
        const prodId = this._optProductionId();
        this._closeMenuBeforeAction();
        this.closeModal();
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "mrp.production",
            res_id: prodId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    onOptLogNote() {
        const target = this.state.optionsTarget;
        this.state.noteModal = {
            productionId: this._optProductionId(),
            draft: stripHtmlToText(target.note || ""),
        };
        this.state.modal = "note";
    }

    async onOptAddStep() {
        const wo = this.state.optionsTarget;
        this.closeModal();
        const action = await this.orm.call("mrp.workorder", "action_add_step", [[wo.id]]);
        await this.action.doAction(action, { onClose: () => this.refreshState() });
    }

    startProposeStepFlow(changeType) {
        this.state.proposeChangeType = changeType;
        const steps = (this.state.optionsTarget && this.state.optionsTarget.steps) || [];
        if (steps.length > 0) {
            this.state.optionsSubmenu = "pick_step";
        } else {
            this.openProposeChangeWizard(false);
        }
    }

    async openProposeChangeWizard(checkId) {
        const wo = this.state.optionsTarget;
        const changeType = this.state.proposeChangeType;
        this.closeModal();
        const action = await this.orm.call("mrp.workorder", "action_propose_change", [
            [wo.id],
            changeType,
            checkId,
        ]);
        await this.action.doAction(action, { onClose: () => this.refreshState() });
    }

    async onOptUpdateTimeSpent() {
        const wo = this.state.optionsTarget;
        const empId = this.activeOperatorId;
        if (!empId) {
            this.notification.add("Select an active operator first.", { type: "warning" });
            return;
        }
        const res = await rpc("/mrp_workorder/shop_floor/action", {
            action_name: "get_employee_duration",
            payload: { workorder_id: wo.id, employee_id: empId },
        });
        this.state.timeSpent = {
            workorderId: wo.id,
            employeeId: empId,
            draft: formatDurationMinutes(res.total_minutes || 0),
        };
        this.state.modal = "time_spent";
    }

    async onSaveTimeSpent() {
        const mins = parseDurationToMinutes(this.state.timeSpent.draft);
        if (mins === null) {
            this.notification.add("The entered duration could not be parsed.", { type: "danger" });
            return;
        }
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "set_employee_duration",
                payload: {
                    workorder_id: this.state.timeSpent.workorderId,
                    employee_id: this.state.timeSpent.employeeId,
                    minutes: mins,
                },
            });
            this.closeModal();
            await this.refreshState();
            this.notification.add("Operator time spent updated.", { type: "success" });
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onOptBlockUnblock() {
        const wo = this.state.optionsTarget;
        this.closeModal();
        if (wo.workcenter_blocked) {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "unblock_workcenter",
                payload: { workcenter_id: wo.workcenter_id },
            });
            await this.refreshState();
            return;
        }
        await this.action.doAction("mrp.act_mrp_block_workcenter_wo", {
            additionalContext: { default_workcenter_id: wo.workcenter_id },
            onClose: () => this.refreshState(),
        });
    }

    openDismissBannerModal() {
        this.state.modal = "dismiss_banner";
    }

    async confirmDismissBanner() {
        try {
            await rpc("/mrp_workorder/rid_of_message_demo_barcodes", {});
            this.state.config.show_demo_banner = false;
            this.closeModal();
        } catch (err) {
            this._notifyError(err);
        }
    }

    closeModal() {
        this.state.modal = null;
    }

    // -----------------------------------------------------------------------
    // Hardware Barcode Scanner Dispatch
    // -----------------------------------------------------------------------
    async onBarcodeScanned(barcode) {
        const code = String(barcode || "").trim();
        if (!code || this.state.modal === "pin") {
            return;
        }
        // Inside Select Stock Quant: treat scan as lot/serial barcode
        if (this.state.modal === "select_quant") {
            this.state.quantData.scanDraft = code;
            await this.onScanQuantManual();
            return;
        }
        // Inside Select Operators: toggle employee badge
        if (this.state.modal === "select_operators") {
            const empId = await this.orm.call("mrp.workcenter", "get_employee_barcode", [code]);
            if (empId) {
                this.toggleOperatorSelection(empId);
            }
            return;
        }
        if (this.state.modal) {
            return;
        }

        const res = await rpc("/mrp_workorder/shop_floor/action", {
            action_name: "resolve_barcode",
            payload: { barcode: code },
        });
        if (!res || res.match === "none") {
            return;
        }
        if (res.match === "command") {
            await this._handleCommandBarcode(res.command);
        } else if (res.match === "mo") {
            this.state.searchTerms = [
                ...this.state.searchTerms.filter((t) => t.field !== "mo"),
                { field: "mo", label: "MO", value: res.production_name },
            ];
            await this.refreshState();
        } else if (res.match === "wo") {
            this.state.searchTerms = this.state.searchTerms.filter((t) => t.field !== "mo");
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "toggle_start_pause",
                payload: { workorder_id: res.workorder_id },
            });
            await this.refreshState();
        } else if (res.match === "employee") {
            await this.onOperatorClick({ id: res.employee_id, name: res.name, has_pin: res.has_pin });
        } else if (res.match === "workcenter") {
            if (!this.state.configuredWcIds.includes(res.workcenter_id)) {
                this._saveConfiguredWorkcenters([...this.state.configuredWcIds, res.workcenter_id]);
            }
            this.selectTab(res.workcenter_id);
            await this.refreshState();
        } else if (res.match === "product") {
            await this._triggerVisibleProductScan(res.product_id);
        }
    }

    async _handleCommandBarcode(cmd) {
        const activeWo =
            this.displayedWoCards.find((w) => w.is_owner_working) || this.displayedWoCards[0];
        if (cmd === "PAUS" && activeWo) {
            await this.onToggleStartPause(activeWo);
        } else if (cmd === "NEXT" && activeWo) {
            const cur = activeWo.steps.find((s) => s.is_current) || activeWo.steps.find((s) => s.quality_state === "none");
            if (cur) {
                await this.onStepAction(activeWo, cur);
            }
        } else if (cmd === "PRPL" && activeWo) {
            const printStep = activeWo.steps.find(
                (s) =>
                    (s.test_type === "print_product_label" || s.test_type === "print_lot_label") &&
                    s.quality_state === "none"
            );
            if (printStep) {
                await this.onStepAction(activeWo, printStep);
            }
        } else if (cmd === "CLWO" && activeWo) {
            await this.onFinishWo(activeWo);
        } else if (cmd === "CLMO") {
            if (this.state.activeTabId === 0 && this.displayedMoCards[0]) {
                await this.onProduceMo(this.displayedMoCards[0]);
            } else if (activeWo) {
                await this.onFinishWo({ ...activeWo, is_last_unfinished_wo: true });
            }
        } else if (activeWo) {
            await this.onCustomCommandBarcode(cmd, activeWo);
        }
    }

    showMoQualityCheckButton(_mo) {
        return false;
    }

    async onMoQualityChecks(_mo) {}

    getWoWarningOptionTiles(_wo) {
        return [];
    }

    isDualPassFailStep(_step) {
        return false;
    }

    getStepCustomIcon(_step) {
        return null;
    }

    getStepResultLabel(_step) {
        return "";
    }

    async onStepPassFail(_wo, _step, _outcome) {}

    async onStepUndo(step) {
        try {
            await rpc("/mrp_workorder/shop_floor/action", {
                action_name: "step_undo",
                payload: { check_id: step.id },
            });
            await this.refreshState();
        } catch (err) {
            this._notifyError(err);
        }
    }

    async onCustomStepAction(_wo, _step, _checkRecord = null) {
        return false;
    }

    async onCustomMoveAction(_mv, _woId, _checkRecord = null) {
        return false;
    }

    async onCustomCommandBarcode(_cmd, _activeWo) {}

    async saveMeasureModal() {}

    async _triggerVisibleProductScan(productId) {
        for (const wo of this.displayedWoCards) {
            for (const step of wo.steps) {
                if (step.move && step.move.product_id === productId && step.quality_state === "none") {
                    await this.onStepAction(wo, step);
                    return;
                }
            }
            for (const mv of [...wo.unlinked_raw_moves, ...wo.unlinked_byproduct_moves]) {
                if (mv.product_id === productId && !mv.picked) {
                    await this.onMoveAction(mv, wo.id);
                    return;
                }
            }
        }
    }

    _notifyError(err) {
        const msg =
            (err && err.data && err.data.message) ||
            (err && err.message) ||
            "Shop Floor action could not be completed.";
        this.notification.add(msg, { type: "danger" });
    }
}

registry.category("actions").add("mrp_display", CompleteShopFloorAction);
