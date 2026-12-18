/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Plugin, proxy, signal, usePlugin } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { ORM } from "@web/core/orm_plugin";
import { BusPlugin } from "@bus/services/bus_plugin";

export const PREP_EVENTS = {
    LOAD_ORDERS: "LOAD_ORDERS",
    CHANGE_STATE_STATUS: "CHANGE_STATE_STATUS",
    POS_ORDER_DELETED: "POS_ORDER_DELETED",
    STATE_BARCODE_UPDATE: "STATE_BARCODE_UPDATE",
    PAPER_STATUS: "PAPER_STATUS",
};

function toNumber(value) {
    if (value === undefined || value === null || value === false) {
        return null;
    }
    const parsed = typeof value === "object" ? value.id : value;
    return parsed === undefined || parsed === null ? null : Number(parsed);
}

export class PrepDisplayService extends Plugin {
    setup() {
        this.orm = usePlugin(ORM);
        this.busPlugin = usePlugin(BusPlugin);
        this.bus = {
            addChannel: (channel) => this.busPlugin.addChannel(channel),
            deleteChannel: (channel) => this.busPlugin.deleteChannel(channel),
            subscribe: (name, callback) => this.busPlugin.subscribe(name, callback),
            unsubscribe: (name, callback) => this.busPlugin.unsubscribe(name, callback),
            addEventListener: (type, listener, opts) =>
                this.busPlugin.addEventListener(type, listener, opts),
            removeEventListener: (type, listener, opts) =>
                this.busPlugin.removeEventListener(type, listener, opts),
        };
        this._selfOrderPaperBound = false;
        this.paperAlerts = signal([]);
        this.state = proxy({ paperDropdownOpen: false, mobileMenuOpen: false });
        this.display = session.preparation_display || { id: null, name: "", access_token: "" };
        this.data = signal({ stages: [], cards: [], categories: [], products: [], presets: [], configs: [] });
        this.currentStageId = signal(null);
        this.sidebarOpen = signal(true);
        this.zoom = signal(1);
        this.recallStack = signal([]);
        this.filters = signal({ time: "all", presetIds: [], categoryIds: [], productIds: [] });
        this.loading = signal(false);
        this.lastNotification = signal(null);
        this.now = signal(Date.now());
        this._tickTimer = null;
        this._tick();
        this._subscribeBus();
        this._loadRecallStack();
    }

    _tick() {
        if (this._tickTimer) {
            window.clearInterval(this._tickTimer);
        }
        this._tickTimer = window.setInterval(() => this.now.set(Date.now()), 30000);
    }

    _loadRecallStack() {
        try {
            const raw = window.sessionStorage.getItem("o_pdis_recall_stack");
            if (raw) {
                this.recallStack.set(JSON.parse(raw));
            }
        } catch (error) {
            this.recallStack.set([]);
        }
    }

    _saveRecallStack(stack) {
        this.recallStack.set(stack);
        try {
            window.sessionStorage.setItem("o_pdis_recall_stack", JSON.stringify(stack));
        } catch (error) {
            // Ignore storage errors
        }
    }

    _subscribeBus() {
        const token = this.display?.access_token || "";
        if (!token) {
            return;
        }
        this.bus.addChannel(token);
        this.bus.subscribe(token + "-" + PREP_EVENTS.LOAD_ORDERS, (payload) => {
            this._handleLoadOrders(payload || {});
        });
        this.bus.subscribe(token + "-" + PREP_EVENTS.CHANGE_STATE_STATUS, (payload) => {
            if (payload) {
                this.loadOrders();
            }
        });
        this.bus.subscribe(token + "-" + PREP_EVENTS.POS_ORDER_DELETED, () => {
            this.loadOrders();
        });
        this.bus.subscribe(token + "-" + PREP_EVENTS.STATE_BARCODE_UPDATE, () => {
            this.loadOrders();
        });
        this.bus.addEventListener("BUS:CONNECT", () => {
            this.bus.addChannel(token);
        });
    }

    async _handleLoadOrders(payload) {
        if (payload.notification) {
            this.lastNotification.set({
                message: payload.notification,
                at: Date.now(),
            });
        }
        if (payload.sound) {
            this._playChime();
        }
        await this.loadOrders();
    }

    _playChime() {
        try {
            const AudioContextClass = window.AudioContext || window.webkitAudioContext;
            if (!AudioContextClass) {
                return;
            }
            const context = new AudioContextClass();
            const oscillator = context.createOscillator();
            const gain = context.createGain();
            oscillator.connect(gain);
            gain.connect(context.destination);
            oscillator.frequency.value = 880;
            gain.gain.value = 0.05;
            oscillator.start();
            oscillator.stop(context.currentTime + 0.15);
        } catch (error) {
            // Sound is best effort only
        }
    }

    async loadOrders() {
        if (!this.display?.id) {
            return;
        }
        this.loading.set(true);
        try {
            const payload = await this.orm.call("pos.prep.display", "load_preparation_data", [
                this.display.id,
            ]);
            this._applyPayload(payload || {});
        } catch (error) {
            console.warn("Preparation display refresh failed:", error);
        } finally {
            this.loading.set(false);
        }
    }

    async refresh() {
        await this.loadOrders();
    }

    _applyPayload(payload) {
        const stages = (payload["pos.prep.stage"] || []).slice().sort((a, b) => {
            const seqA = toNumber(a.sequence) ?? 0;
            const seqB = toNumber(b.sequence) ?? 0;
            return seqA === seqB ? (toNumber(a.id) ?? 0) - (toNumber(b.id) ?? 0) : seqA - seqB;
        });
        const stageMap = new Map(stages.map((stage) => [toNumber(stage.id), stage]));
        const categories = payload["pos.category"] || [];
        const products = payload["product.product"] || [];
        const presets = payload["pos.preset"] || [];
        const configs = payload["pos.config"] || [];
        const orders = payload["pos.order"] || [];
        const orderMap = new Map(orders.map((order) => [toNumber(order.id), order]));
        const productMap = new Map(products.map((product) => [toNumber(product.id), product]));
        const orderLines = payload["pos.order.line"] || [];
        const orderLineMap = new Map(orderLines.map((line) => [toNumber(line.id), line]));
        const prepOrders = payload["pos.prep.order"] || [];
        const prepOrderMap = new Map(prepOrders.map((order) => [toNumber(order.id), order]));
        const prepLines = payload["pos.prep.line"] || [];
        const additional = payload.additional || {};

        const cardsByKey = new Map();
        for (const rawLine of prepLines) {
            const line = { ...rawLine };
            line.id = toNumber(rawLine.id);
            line.todo = Boolean(rawLine.todo);
            line.quantity = Number(rawLine.quantity || 0);
            line.cancelled = Number(rawLine.cancelled || 0);
            line.prep_order_id = toNumber(rawLine.prep_order_id);
            line.pos_order_line_id = toNumber(rawLine.pos_order_line_id);
            line.stage_id = toNumber(rawLine.stage_id);
            line.last_stage_id = toNumber(rawLine.last_stage_id);
            line.product_id = toNumber(rawLine.product_id);
            line.product = productMap.get(line.product_id) || null;
            line.stage = stageMap.get(line.stage_id) || null;
            line.orderline = orderLineMap.get(line.pos_order_line_id) || null;
            if (line.orderline) {
                line.orderline.product = productMap.get(toNumber(line.orderline.product_id)) || null;
            }
            const prepOrder = prepOrderMap.get(line.prep_order_id);
            const orderId = toNumber(prepOrder?.pos_order_id);
            const order = orderMap.get(orderId);
            if (!order) {
                continue;
            }
            const stage = line.stage;
            const stageKey = toNumber(stage?.id) ?? "none";
            const cardKey = `${line.prep_order_id}-${stageKey}`;
            if (!cardsByKey.has(cardKey)) {
                cardsByKey.set(cardKey, {
                    key: cardKey,
                    id: line.prep_order_id,
                    prep_order: prepOrder,
                    order,
                    stage,
                    stage_id: toNumber(stage?.id),
                    lines: [],
                    preset: presets.find((preset) => toNumber(preset.id) === toNumber(order.preset_id)) || null,
                    extra: {
                        tables: additional["restaurant.table"] || [],
                        courses: additional["restaurant.order.course"] || [],
                    },
                });
            }
            cardsByKey.get(cardKey).lines.push(line);
        }

        const cards = Array.from(cardsByKey.values());
        const stageIndex = new Map(stages.map((stage, index) => [toNumber(stage.id), index]));
        const finalStageId = stages.length ? toNumber(stages[stages.length - 1].id) : null;
        const sortValue = (card) => {
            const lines = card.lines || [];
            if (card.stage_id === finalStageId) {
                const stamps = lines.map((line) => (line.last_stage_change ? Date.parse(line.last_stage_change) : 0));
                return -(Math.max(0, ...stamps) || 0);
            }
            const presetTime = card.order?.preset_time ? Date.parse(card.order.preset_time) : 0;
            if (presetTime) {
                return presetTime;
            }
            const stamps = lines.map((line) => (line.last_stage_change ? Date.parse(line.last_stage_change) : 0));
            return Math.min(...(stamps.length ? stamps : [0]));
        };
        cards.sort((a, b) => {
            const idxA = stageIndex.get(a.stage_id) ?? 0;
            const idxB = stageIndex.get(b.stage_id) ?? 0;
            if (idxA !== idxB) {
                return idxA - idxB;
            }
            return sortValue(a) - sortValue(b);
        });
        for (const card of cards) {
            card.lines.sort((a, b) => (a.id || 0) - (b.id || 0));
        }
        this.data.set({ stages, cards, categories, products, presets, configs });
    }

    get stages() {
        return this.data().stages || [];
    }

    get cards() {
        return this.data().cards || [];
    }

    get finalStage() {
        const stages = this.stages;
        return stages.length ? stages[stages.length - 1] : null;
    }

    getStageCount(stageId) {
        const target = toNumber(stageId);
        if (target === null) {
            return this.cards.length;
        }
        return this.cards.filter((card) => card.stage_id === target).length;
    }

    setStage(stageId) {
        this.currentStageId.set(stageId === undefined ? null : toNumber(stageId));
    }

    toggleSidebar() {
        this.sidebarOpen.set(!this.sidebarOpen());
    }

    setZoom(value) {
        const clamped = Math.min(1.5, Math.max(0.75, Math.round(value * 100) / 100));
        this.zoom.set(clamped);
    }

    getFilteredOrdersKey(order) {
        return String(toNumber(order?.id) ?? order?.uuid ?? "");
    }

    getOrderlineInfo(orderline) {
        const line = orderline || {};
        return {
            line,
            checked: !line.todo,
            cancelled: line.cancelled > 0,
        };
    }

    getVisibleCards() {
        const stageId = this.currentStageId();
        const filters = this.filters();
        const cards = this.cards;
        const now = new Date(this.now());
        const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        const startOfTomorrow = new Date(startOfToday.getTime() + 86400000);
        const startOfNextDays = new Date(startOfTomorrow.getTime() + 86400000);
        return cards.filter((card) => {
            if (stageId !== null && card.stage_id !== stageId) {
                return false;
            }
            if (filters.time !== "all") {
                const presetDate = card.order?.preset_time
                    ? new Date(card.order.preset_time)
                    : new Date(card.order?.date_order || card.lines[0]?.last_stage_change || Date.now());
                if (filters.time === "today" && !(presetDate >= startOfToday && presetDate < startOfTomorrow)) {
                    return false;
                }
                if (filters.time === "tomorrow" && !(presetDate >= startOfTomorrow && presetDate < startOfNextDays)) {
                    return false;
                }
                if (filters.time === "next" && !(presetDate >= startOfNextDays)) {
                    return false;
                }
            }
            if (filters.presetIds.length) {
                if (!filters.presetIds.includes(toNumber(card.order?.preset_id))) {
                    return false;
                }
            }
            if (filters.categoryIds.length) {
                const matches = card.lines.some((line) => {
                    const catIds = (line.product?.pos_categ_ids || []).map(toNumber);
                    return catIds.some((id) => filters.categoryIds.includes(id));
                });
                if (!matches) {
                    return false;
                }
            }
            if (filters.productIds.length) {
                const matches = card.lines.some((line) => filters.productIds.includes(line.product_id));
                if (!matches) {
                    return false;
                }
            }
            return true;
        });
    }

    setTimeFilter(time) {
        this.filters.set({ ...this.filters(), time });
    }

    togglePresetFilter(presetId) {
        const filters = this.filters();
        const id = toNumber(presetId);
        const presetIds = filters.presetIds.includes(id)
            ? filters.presetIds.filter((value) => value !== id)
            : [...filters.presetIds, id];
        this.filters.set({ ...filters, presetIds });
    }

    toggleCategoryFilter(categoryId) {
        const filters = this.filters();
        const id = toNumber(categoryId);
        const categoryIds = filters.categoryIds.includes(id)
            ? filters.categoryIds.filter((value) => value !== id)
            : [...filters.categoryIds, id];
        this.filters.set({ ...filters, categoryIds });
    }

    toggleProductFilter(productId) {
        const filters = this.filters();
        const id = toNumber(productId);
        const productIds = filters.productIds.includes(id)
            ? filters.productIds.filter((value) => value !== id)
            : [...filters.productIds, id];
        this.filters.set({ ...filters, productIds });
    }

    clearFilters() {
        this.filters.set({ time: "all", presetIds: [], categoryIds: [], productIds: [] });
    }

    async tickLine(line) {
        if (!line?.id) {
            return;
        }
        await this.orm.call("pos.prep.line", "change_state_status", [[{ id: line.id, todo: !line.todo }]]);
        await this.loadOrders();
    }

    async advanceCard(card) {
        if (!card || !card.lines?.length) {
            return;
        }
        const ticked = card.lines.filter((line) => !line.todo);
        const targets = ticked.length ? ticked : card.lines;
        const lineIds = targets.map((line) => line.id);
        await this.orm.call("pos.prep.line", "change_prep_line_stage", [lineIds, 1, this.display.id]);
        const stack = [...this.recallStack(), { stageId: card.stage_id, lineIds, at: Date.now() }].slice(-50);
        this._saveRecallStack(stack);
        await this.loadOrders();
    }

    async resetCard(card) {
        if (!card?.lines?.length) {
            return;
        }
        await this.orm.call("pos.prep.line", "change_prep_line_stage", [
            card.lines.map((line) => line.id),
            0,
            this.display.id,
        ]);
        await this.loadOrders();
    }

    async doneCard(card) {
        if (!card?.lines?.length) {
            return;
        }
        await this.orm.call("pos.prep.line", "change_state_status", [
            card.lines.map((line) => ({ id: line.id, todo: false })),
        ]);
        await this.loadOrders();
    }

    async doneAll() {
        const cards = this.getVisibleCards();
        const payload = cards.flatMap((card) => card.lines.map((line) => ({ id: line.id, todo: false })));
        if (!payload.length) {
            return;
        }
        await this.orm.call("pos.prep.line", "change_state_status", [payload]);
        await this.loadOrders();
    }

    async resetAll() {
        if (!this.display?.id) {
            return;
        }
        await this.orm.call("pos.prep.display", "reset", [this.display.id]);
        await this.loadOrders();
    }

    async recall() {
        const stack = this.recallStack();
        if (!stack.length) {
            return;
        }
        const entry = stack[stack.length - 1];
        if (Date.now() - entry.at > 10 * 60 * 1000) {
            this._saveRecallStack(stack.slice(0, -1));
            return;
        }
        await this.orm.call("pos.prep.line", "change_prep_line_stage", [entry.lineIds, -1, this.display.id]);
        this._saveRecallStack(stack.slice(0, -1));
        await this.loadOrders();
    }

    async changeLineStage(line, direction) {
        if (!line?.id) {
            return;
        }
        await this.orm.call("pos.prep.line", "change_prep_line_stage", [[line.id], direction, this.display.id]);
        await this.loadOrders();
    }

    getSectionShowMore() {
        return false;
    }

    destroy() {
        if (this._tickTimer) {
            window.clearInterval(this._tickTimer);
            this._tickTimer = null;
        }
    }
}

registry.category("services").add("preparation_display", {
    dependencies: [],
    start() {
        return usePlugin(PrepDisplayService);
    },
});