// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";

export class WorkbookBusTransport {
    constructor({ busService, resModel, resId, shareId = null, accessToken = null }) {
        this._bus = busService;
        this._model = resModel;
        this._recordId = resId;
        this._shareId = shareId;
        this._token = accessToken;
        this._subscribers = [];
        this._active = false;
        this._topic = this._composeTopic();
        this._dispatchIncoming = (msg) => {
            if (!msg) {
                return;
            }
            this._subscribers.forEach((entry) => entry.handler(msg));
        };
    }

    _composeTopic() {
        const segments = ["spreadsheet_collaborative_session", this._model, String(this._recordId)];
        if (this._shareId && this._token) {
            segments.push(String(this._shareId), String(this._token));
        } else if (this._token) {
            segments.push(String(this._token));
        }
        return segments.join(":");
    }

    _attachBus() {
        if (this._active || !this._bus) {
            return;
        }
        this._active = true;
        this._bus.addChannel(this._topic);
        this._bus.subscribe("spreadsheet", this._dispatchIncoming);
    }

    async sendMessage(payload) {
        const endpoint = `/spreadsheet/${this._model}/${this._recordId}/dispatch`;
        const body = this._token ? { message: payload, access_token: this._token } : { message: payload };
        try {
            const accepted = await rpc(endpoint, body);
            if (!accepted && payload.type === "REMOTE_REVISION") {
                return;
            }
        } catch (err) {
            if (err && (err.name === "ConnectionLostError" || err.name === "AbortError")) {
                const offlineErr = new Error(err.message || "Connection lost");
                offlineErr.name = "ClientDisconnectedError";
                throw offlineErr;
            }
            throw err;
        }
    }

    onNewMessage(subscriberId, handler) {
        this._attachBus();
        this._subscribers.push({ subscriberId, handler });
    }

    leave(subscriberId) {
        this._subscribers = this._subscribers.filter((entry) => entry.subscriberId !== subscriberId);
        if (!this._subscribers.length && this._active && this._bus) {
            this._active = false;
            this._bus.unsubscribe("spreadsheet", this._dispatchIncoming);
            this._bus.deleteChannel(this._topic);
        }
    }
}

export const SpreadsheetCollaborativeChannel = WorkbookBusTransport;

const collaborativeTransportFactory = {
    dependencies: ["bus_service"],
    start(_env, deps) {
        return {
            makeChannel(options) {
                return new WorkbookBusTransport({
                    busService: deps.bus_service,
                    ...options,
                });
            },
        };
    },
};

registry.category("services").add("spreadsheet_collaborative", collaborativeTransportFactory);
