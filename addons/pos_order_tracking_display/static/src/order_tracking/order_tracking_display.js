/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onMounted, onWillUnmount, proxy, t, useProps, whenReady } from "@odoo/owl";  // pdis-bridge
import { mountComponent } from "@web/env";  // pdis-bridge
import { rpc } from "@web/core/network/rpc";  // pdis-bridge
import { useService } from "@web/core/utils/hooks";  // pdis-bridge

const TICKER_MS = 10000;

export class Orders extends Component {  // pdis-bridge
    static template = "pos_order_tracking_display.Orders";  // pdis-bridge
    props = useProps({
        numbers: t.array().optional([]),  // pdis-bridge
        variant: t.string().optional("waiting"),  // pdis-bridge
    });

    get list() {
        return this.props.numbers || [];  // pdis-bridge
    }
}

export class OrderStatusDisplay extends Component {  // pdis-bridge
    static template = "pos_order_tracking_display.OrderStatusDisplay";  // pdis-bridge
    static components = { Orders };  // pdis-bridge
    props = useProps({
        payload: t.object().optional({}),  // pdis-bridge
    });

    setup() {
        this.bus = useService("bus_service");  // pdis-bridge
        this.state = proxy({
            almostThere: this.initial.almostThere,  // pdis-bridge
            ready: this.initial.ready,  // pdis-bridge
            readySince: this.initial.readySince,  // pdis-bridge
            portrait: this.isPortrait(),  // pdis-bridge
        });
        this.handleResize = () => {  // pdis-bridge
            this.state.portrait = this.isPortrait();  // pdis-bridge
        };
        this.tickTimer = null;
        onMounted(() => {
            window.addEventListener("resize", this.handleResize);  // pdis-bridge
            const token = this.payload.accessToken || "";  // pdis-bridge
            if (token) {
                this.bus.addChannel(token);  // pdis-bridge
                this.bus.subscribe(token + "-NEW_ORDERS", () => {  // pdis-bridge
                    this.fetchOrders();
                });
                this.bus.addEventListener("BUS:CONNECT", () => {  // pdis-bridge
                    this.bus.addChannel(token);  // pdis-bridge
                });
            }
            if (this.payload.autoClear) {  // pdis-bridge
                this.tickTimer = window.setInterval(() => this.pruneExpired(), TICKER_MS);  // pdis-bridge
            }
        });
        onWillUnmount(() => {
            window.removeEventListener("resize", this.handleResize);  // pdis-bridge
            if (this.tickTimer) {
                window.clearInterval(this.tickTimer);  // pdis-bridge
            }
        });
    }

    get payload() {
        return this.props.payload || {};  // pdis-bridge
    }

    get initial() {
        const data = this.payload.initialData || {};  // pdis-bridge
        return {
            almostThere: data.notDone || [],  // pdis-bridge
            ready: data.done || [],
            readySince: data.ordersCompletedReadyDate || {},  // pdis-bridge
        };
    }

    isPortrait() {
        return window.innerHeight > window.innerWidth;  // pdis-bridge
    }

    async fetchOrders() {
        try {
            const result = await rpc("/pos-order-tracking/get_orders", {  // pdis-bridge
                access_token: this.payload.accessToken,  // pdis-bridge
            });
            const orders = result?.orders || {};  // pdis-bridge
            const previous = this.state.ready;  // pdis-bridge
            const incoming = orders.done || [];  // pdis-bridge
            const now = Date.now();
            const since = Object.assign({}, this.state.readySince);  // pdis-bridge
            for (const number of incoming) {  // pdis-bridge
                if (!previous.includes(number) && !since[number]) {  // pdis-bridge
                    since[number] = new Date(now).toISOString();  // pdis-bridge
                }
            }
            this.state.readySince = since;  // pdis-bridge
            this.state.ready = incoming;  // pdis-bridge
            this.state.almostThere = orders.notDone || [];  // pdis-bridge
        } catch (error) {
            console.warn("Order status refresh failed:", error);  // pdis-bridge
        }
    }

    pruneExpired() {
        if (!this.payload.autoClear) {  // pdis-bridge
            return;
        }
        const limitMs = Number(this.payload.clearTimeInterval || 10) * 60 * 1000;  // pdis-bridge
        const now = Date.now();
        const keep = [];
        for (const number of this.state.ready) {  // pdis-bridge
            const stamp = this.state.readySince[number];  // pdis-bridge
            if (stamp && now - new Date(stamp).getTime() >= limitMs) {  // pdis-bridge
                continue;
            }
            keep.push(number);
        }
        if (keep.length !== this.state.ready.length) {  // pdis-bridge
            this.state.ready = keep;
        }
    }
}

export function mountOrderTrackingStatus(target) {  // pdis-bridge
    const dataEl = document.getElementById("pos_order_tracking_data");  // pdis-bridge
    let payload = {};
    try {
        payload = JSON.parse(dataEl?.textContent || "{}");  // pdis-bridge
    } catch (error) {
        console.error("Invalid order tracking payload", error);  // pdis-bridge
    }
    return mountComponent(OrderStatusDisplay, target, { props: { payload } });  // pdis-bridge
}

whenReady(() => {
    const rootEl = document.getElementById("pos_order_tracking_root");  // pdis-bridge
    if (rootEl) {
        mountOrderTrackingStatus(rootEl);  // pdis-bridge
    }
});
