/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onMounted, onWillUnmount, proxy, t, useProps, whenReady } from "@odoo/owl";
import { mountComponent } from "@web/env";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

const TICKER_MS = 10000;

export class Orders extends Component {
    static template = "pos_order_tracking_display.Orders";
    props = useProps({
        numbers: t.array().optional([]),
        variant: t.string().optional("waiting"),
    });

    get list() {
        return this.props.numbers || [];
    }
}

export class OrderStatusDisplay extends Component {
    static template = "pos_order_tracking_display.OrderStatusDisplay";
    static components = { Orders };
    props = useProps({
        payload: t.object().optional({}),
    });

    setup() {
        this.bus = useService("bus_service");
        this.state = proxy({
            almostThere: this.initial.almostThere,
            ready: this.initial.ready,
            readySince: this.initial.readySince,
            portrait: this.isPortrait(),
        });
        this.handleResize = () => {
            this.state.portrait = this.isPortrait();
        };
        this.tickTimer = null;
        onMounted(() => {
            window.addEventListener("resize", this.handleResize);
            const token = this.payload.accessToken || "";
            if (token) {
                this.bus.addChannel(token);
                this.bus.subscribe(token + "-NEW_ORDERS", () => {
                    this.fetchOrders();
                });
                this.bus.addEventListener("BUS:CONNECT", () => {
                    this.bus.addChannel(token);
                });
            }
            if (this.payload.autoClear) {
                this.tickTimer = window.setInterval(() => this.pruneExpired(), TICKER_MS);
            }
        });
        onWillUnmount(() => {
            window.removeEventListener("resize", this.handleResize);
            if (this.tickTimer) {
                window.clearInterval(this.tickTimer);
            }
        });
    }

    get payload() {
        return this.props.payload || {};
    }

    get initial() {
        const data = this.payload.initialData || {};
        return {
            almostThere: data.notDone || [],
            ready: data.done || [],
            readySince: data.ordersCompletedReadyDate || {},
        };
    }

    isPortrait() {
        return window.innerHeight > window.innerWidth;
    }

    async fetchOrders() {
        try {
            const result = await rpc("/pos-order-tracking/get_orders", {
                access_token: this.payload.accessToken,
            });
            const orders = result?.orders || {};
            const previous = this.state.ready;
            const incoming = orders.done || [];
            const now = Date.now();
            const since = Object.assign({}, this.state.readySince);
            for (const number of incoming) {
                if (!previous.includes(number) && !since[number]) {
                    since[number] = new Date(now).toISOString();
                }
            }
            this.state.readySince = since;
            this.state.ready = incoming;
            this.state.almostThere = orders.notDone || [];
        } catch (error) {
            console.warn("Order status refresh failed:", error);
        }
    }

    pruneExpired() {
        if (!this.payload.autoClear) {
            return;
        }
        const limitMs = Number(this.payload.clearTimeInterval || 10) * 60 * 1000;
        const now = Date.now();
        const keep = [];
        for (const number of this.state.ready) {
            const stamp = this.state.readySince[number];
            if (stamp && now - new Date(stamp).getTime() >= limitMs) {
                continue;
            }
            keep.push(number);
        }
        if (keep.length !== this.state.ready.length) {
            this.state.ready = keep;
        }
    }
}

export function mountOrderTrackingStatus(target) {
    const dataEl = document.getElementById("pos_order_tracking_data");
    let payload = {};
    try {
        payload = JSON.parse(dataEl?.textContent || "{}");
    } catch (error) {
        console.error("Invalid order tracking payload", error);
    }
    return mountComponent(OrderStatusDisplay, target, { props: { payload } });
}

whenReady(() => {
    const rootEl = document.getElementById("pos_order_tracking_root");
    if (rootEl) {
        mountOrderTrackingStatus(rootEl);
    }
});
