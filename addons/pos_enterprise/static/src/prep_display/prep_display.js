/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onMounted, onWillUnmount, proxy, t, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

function parseColor(hex) {
    if (!hex || typeof hex !== "string") {
        return [200, 201, 203];
    }
    const clean = hex.replace("#", "");
    const full = clean.length === 3 ? clean.split("").map((c) => c + c).join("") : clean;
    const value = parseInt(full, 16);
    if (Number.isNaN(value) || full.length !== 6) {
        return [200, 201, 203];
    }
    return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function contrastText(hex) {
    const [r, g, b] = parseColor(hex);
    const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    return luminance > 0.5 ? "#000000" : "#ffffff";
}

export class Navbar extends Component {
    static template = "pos_preparation_display.Navbar";
    static components = {};
    props = useProps({ stageId: t.any().optional() });

    setup() {
        this.service = useService("preparation_display");
        this.state = this.service?.state || proxy({});
        this.state.mobileMenuOpen = false;
    }

    get stageId() {
        return this.props.stageId ?? this.service.currentStageId?.() ?? null;
    }

    get stages() {
        return this.service?.stages || [];
    }

    get display() {
        return this.service?.display || {};
    }

    get isFinalStageSelected() {
        const finalStage = this.service?.finalStage;
        return Boolean(finalStage && this.stageId === Number(finalStage.id));
    }

    get canRecall() {
        return (this.service?.recallStack?.() || []).length > 0;
    }

    selectStage(stageId) {
        this.service.setStage(stageId);
    }

    toggleSidebar() {
        this.service.toggleSidebar();
    }

    async toggleTheme() {
        const isDark = document.cookie.split(";").some((c) => c.trim() === "prep_theme=dark");
        const nextTheme = isDark ? "light" : "dark";
        document.cookie = `prep_theme=${nextTheme}; path=/; max-age=31536000; SameSite=Lax`;
        await rpc("/pos_preparation_display/change_theme", { theme: nextTheme }).catch(() => {});
        window.location.reload();
    }

    toggleMobileMenu() {
        this.state.mobileMenuOpen = !this.state.mobileMenuOpen;
    }

    async recall() {
        await this.service.recall();
    }

    async doneAll() {
        await this.service.doneAll();
    }

    async resetAll() {
        await this.service.resetAll();
    }

    close() {
        window.history.back();
    }
}

export class Stages extends Component {
    static template = "pos_preparation_display.Stages";
    props = useProps({});

    setup() {
        this.service = useService("preparation_display");
    }

    get stages() {
        return this.service?.stages || [];
    }

    get stageId() {
        return this.service.currentStageId?.() ?? null;
    }

    countFor(stage) {
        return this.service.getStageCount(stage.id);
    }

    isSelected(stage) {
        return this.stageId !== null && Number(this.stageId) === Number(stage.id);
    }

    select(stage) {
        if (!stage) {
            this.service.setStage(null);
            return;
        }
        this.service.setStage(this.isSelected(stage) ? null : stage.id);
    }

    stageStyle(stage) {
        const color = stage.color || "#C8C9CB";
        return `background-color: ${color}; color: ${contrastText(color)};`;
    }
}

Navbar.components = { Stages };

export class Category extends Component {
    static template = "pos_preparation_display.Category";
    props = useProps({ category: t.object() });

    setup() {
        this.service = useService("preparation_display");
    }

    get category() {
        return this.props.category;
    }

    get products() {
        const categoryId = Number(this.category?.id);
        return (this.service.data?.()?.products || []).filter((product) =>
            (product.pos_categ_ids || []).map((id) => Number(typeof id === "object" ? id.id : id)).includes(categoryId)
        );
    }

    get isSelected() {
        return this.service.filters().categoryIds.includes(Number(this.category?.id));
    }

    toggle() {
        this.service.toggleCategoryFilter(this.category.id);
    }

    toggleProduct(product) {
        this.service.toggleProductFilter(product.id);
    }

    isProductSelected(product) {
        return this.service.filters().productIds.includes(Number(product.id));
    }

    productCount(product) {
        return 1;
    }
}

export class SidebarContent extends Component {
    static template = "pos_preparation_display.SidebarContent";
    static components = { Category };
    props = useProps({});

    setup() {
        this.service = useService("preparation_display");
    }

    get timeFilter() {
        return this.service.filters().time;
    }

    setTime(time) {
        this.service.setTimeFilter(time);
    }

    get presets() {
        return this.service.data?.()?.presets || [];
    }

    get categories() {
        return this.service.data?.()?.categories || [];
    }

    get timeOptions() {
        return [
            { key: "all", label: "All" },
            { key: "today", label: "Today" },
            { key: "tomorrow", label: "Tomorrow" },
            { key: "next", label: "Next days" },
        ];
    }

    isPresetSelected(preset) {
        return this.service.filters().presetIds.includes(Number(preset.id));
    }

    togglePreset(preset) {
        this.service.togglePresetFilter(preset.id);
    }

    isCategorySelected(category) {
        return this.service.filters().categoryIds.includes(Number(category.id));
    }

    toggleCategory(category) {
        this.service.toggleCategoryFilter(category.id);
    }

    clearFilters() {
        this.service.clearFilters();
    }
}

export class Sidebar extends Component {
    static template = "pos_preparation_display.Sidebar";
    static components = { SidebarContent };
    props = useProps({});

    setup() {
        this.service = useService("preparation_display");
    }

    get open() {
        return this.service.sidebarOpen?.() ?? true;
    }

    get zoom() {
        return this.service.zoom?.() ?? 1;
    }

    zoomIn() {
        this.service.setZoom(this.zoom + 0.05);
    }

    zoomOut() {
        this.service.setZoom(this.zoom - 0.05);
    }

    toggle() {
        this.service.toggleSidebar();
    }
}

export class Orderline extends Component {
    static template = "pos_preparation_display.Orderline";
    props = useProps({ line: t.object(), onTick: t.function().optional() });

    setup() {
        this.service = useService("preparation_display");
    }

    get line() {
        return this.props.line;
    }

    get info() {
        return this.service.getOrderlineInfo(this.line);
    }

    get productName() {
        return this.line?.product?.name || this.line?.orderline?.product?.name || this.line?.product?.display_name || "";
    }

    get notes() {
        const notes = [];
        const line = this.line;
        if (line?.orderline?.customer_note) {
            notes.push({ kind: "customer", text: line.orderline.customer_note });
        }
        if (line?.orderline?.note) {
            notes.push({ kind: "internal", text: line.orderline.note });
        }
        return notes;
    }

    get cancelled() {
        return (this.line?.cancelled || 0) > 0;
    }

    get pending() {
        return Boolean(this.info?.pending);
    }

    async onClick() {
        await this.service.tickLine(this.line);
    }
}

export class Order extends Component {
    static template = "pos_preparation_display.Order";
    static components = { Orderline };
    props = useProps({ card: t.object() });

    setup() {
        this.service = useService("preparation_display");
        this.state = this.service?.state || proxy({});
    }

    get card() {
        return this.props.card;
    }

    get order() {
        return this.card?.order || {};
    }

    get stage() {
        return this.card?.stage || null;
    }

    get lines() {
        return (this.card?.lines || []).filter((line) => !(line.cancelled > 0 && line.cancelled >= line.quantity));
    }

    getLines() {
        return this.card?.lines || [];
    }

    get cardColor() {
        return "";
    }

    get headerLabel() {
        return (
            this.order?.floating_order_name ||
            this.order?.tracking_number ||
            this.order?.pos_reference ||
            this.order?.name ||
            ""
        );
    }

    get isPending() {
        return false;
    }

    get customerCount() {
        return toNumberOrNull(this.order?.customer_count);
    }

    get table() {
        return null;
    }

    get course() {
        return null;
    }

    get preset() {
        return this.card?.preset || null;
    }

    get presetLabel() {
        return this.preset?.name || "";
    }

    get presetTimeLabel() {
        const raw = this.order?.preset_time;
        if (!raw) {
            return "";
        }
        const date = new Date(raw);
        if (Number.isNaN(date.getTime())) {
            return "";
        }
        const hours = String(date.getHours()).padStart(2, "0");
        const minutes = String(date.getMinutes()).padStart(2, "0");
        return `${hours}:${minutes}`;
    }

    get stageLabel() {
        return this.stage?.name || "";
    }

    get stageBadgeStyle() {
        const color = this.stage?.color || "#C8C9CB";
        return `background-color: ${color}; color: ${contrastText(color)};`;
    }

    get isFinalStage() {
        const stages = this.service?.stages || [];
        if (!stages.length || !this.stage) {
            return false;
        }
        return Number(stages[stages.length - 1].id) === Number(this.stage.id);
    }

    get isAlert() {
        if (this.isFinalStage || !this.stage) {
            return false;
        }
        const alertTimer = Number(this.stage.alert_timer || 0);
        return alertTimer > 0 && this.timerMinutes > alertTimer;
    }

    get timerMinutes() {
        if (this.isFinalStage) {
            return Math.trunc(Number(this.card?.prep_order?.completion_time || 0));
        }
        const timestamps = (this.card?.lines || [])
            .map((line) => {
                const raw = line.last_stage_change;
                if (!raw) {
                    return null;
                }
                const iso = /([zZ]|[+-]\d\d:?\d\d)$/.test(raw) ? raw : `${raw.replace(" ", "T")}Z`;
                return Date.parse(iso);
            })
            .filter((value) => value !== null);
        if (!timestamps.length) {
            return 0;
        }
        const oldest = Math.min(...timestamps);
        const nowValue = Number(this.service?.now?.() || Date.now());
        return Math.max(0, Math.floor((nowValue - oldest) / 60000));
    }

    get displayDuration() {
        return `${this.timerMinutes}'`;
    }

    tickLine(line) {
        return this.service.tickLine(line);
    }

    async advanceCard() {
        if (this.isFinalStage) {
            return;
        }
        await this.service.advanceCard(this.card);
    }

    async resetCard() {
        await this.service.resetCard(this.card);
    }

    async doneCard() {
        await this.service.doneCard(this.card);
    }
}

function toNumberOrNull(value) {
    if (value === undefined || value === null || value === false || value === "") {
        return null;
    }
    const parsed = Number(value);
    return Number.isNaN(parsed) ? null : parsed;
}

export class PrepDisplay extends Component {
    static template = "pos_preparation_display.PrepDisplay";
    static components = { Navbar, Stages, Sidebar, Order };
    props = useProps({});

    setup() {
        this.service = useService("preparation_display");
        this.state = this.service?.state || proxy({});
        const root = document.getElementById("pos_preparation_display_root");
        if (root) {
            root.style.setProperty("--o-pdis-zoom", this.service.zoom?.() ?? 1);
        }
        onMounted(() => {
            this.service.loadOrders();
        });
        onWillUnmount(() => {
            this.service.destroy?.();
        });
    }

    getFilteredOrdersKey(order) {
        return this.service.getFilteredOrdersKey(order);
    }

    getOrderlineInfo(orderline) {
        return this.service.getOrderlineInfo(orderline);
    }

    get tables() {
        return [];
    }

    get visibleCards() {
        return this.service.getVisibleCards?.() || [];
    }

    get hasValidProduct() {
        const products = this.service.data?.()?.products || [];
        return products.some((product) => Number(product.lst_price || 0) >= 0);
    }

    get zoom() {
        return this.service.zoom?.() ?? 1;
    }

    get zoomStyle() {
        return `zoom: ${this.zoom};`;
    }
}
