// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { mountComponent } from "@web/env";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

import { PushNotificationRequest } from "./push_notification_request";

const DISMISS_KEY = "social_push_notifications_dismissed";

function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const normalized = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    const rawData = window.atob(normalized);
    const output = new Uint8Array(rawData.length);
    for (let index = 0; index < rawData.length; index++) {
        output[index] = rawData.charCodeAt(index);
    }
    return output;
}

class PushNotificationRequestInteraction extends Interaction {
    static selector = "#o_social_push_notifications_root";

    async start() {
        if (
            !("serviceWorker" in navigator) ||
            !("PushManager" in window) ||
            !("Notification" in window)
        ) {
            return;
        }
        try {
            this.config = await rpc("/social_push_notifications/fetch_push_configuration", {});
        } catch {
            return;
        }
        if (!this.config?.enabled) {
            return;
        }
        this.registration = await this.registerServiceWorker();
        if (!this.registration) {
            return;
        }
        if (Notification.permission === "granted") {
            try {
                await this.subscribe();
            } catch {
                // A later user action can retry the registration.
            }
        } else if (Notification.permission === "default" && !this.isDismissed()) {
            const delay = Math.max(0, Number(this.config.delay) || 0);
            window.setTimeout(() => {
                if (this.el?.isConnected) {
                    this.showPopup();
                }
            }, delay * 1000);
        }
    }

    isDismissed() {
        try {
            return window.localStorage.getItem(DISMISS_KEY) === "1";
        } catch {
            return false;
        }
    }

    dismiss() {
        try {
            window.localStorage.setItem(DISMISS_KEY, "1");
        } catch {
            // Storage can be unavailable in private contexts.
        }
    }

    async registerServiceWorker() {
        try {
            return await navigator.serviceWorker.register(
                this.config.service_worker_url ||
                    "/social_push_notifications/service_worker.js",
                { scope: "/" }
            );
        } catch {
            return null;
        }
    }

    async subscribe() {
        if (!this.config?.vapid_public_key) {
            return;
        }
        const registration = await navigator.serviceWorker.ready;
        let subscription = await registration.pushManager.getSubscription();
        if (!subscription) {
            subscription = await registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: urlBase64ToUint8Array(this.config.vapid_public_key),
            });
        }
        const rawSubscription = subscription.toJSON();
        await rpc('/social_push_notifications/save_push_subscription', {
            endpoint: subscription.endpoint,
            keys: rawSubscription.keys,
            vapid_public_key: this.config.vapid_public_key,
        });
    }

    async showPopup() {
        if (this.popup || !this.el?.isConnected) {
            return;
        }
        const host = document.createElement("div");
        host.className = "o_social_push_request_host";
        document.body.appendChild(host);
        this.popup = await mountComponent(PushNotificationRequest, host, {
            props: {
                title: this.config.title,
                body: this.config.body,
                iconUrl: this.config.icon_url,
                onAllow: async () => {
                    const permission = await Notification.requestPermission();
                    if (permission !== 'granted') {
                        throw new Error("Notifications were not allowed in the browser.");
                    }
                    await this.subscribe();
                },
                onClose: () => {
                    this.dismiss();
                    host.remove();
                    this.popup = null;
                },
            },
        });
    }
}

export { PushNotificationRequestInteraction };

const interactionKey = "social_push_notifications.push_notification_request";
registry.category("public.interactions").add(interactionKey, PushNotificationRequestInteraction);
