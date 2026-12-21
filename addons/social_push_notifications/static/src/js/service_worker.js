// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

self.addEventListener("install", () => {
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
    let payload = {};
    try {
        payload = event.data ? event.data.json() : {};
    } catch {
        payload = { body: event.data ? event.data.text() : "" };
    }
    const title = payload.title || "Notification";
    const options = {
        body: payload.body || "",
        icon: payload.icon || undefined,
        tag: payload.tag || undefined,
        data: {
            url: payload.url || "/",
        },
    };
    event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    const targetUrl =
        (event.notification.data && event.notification.data.url) || "/";
    event.waitUntil(
        self.clients
            .matchAll({ type: "window", includeUncontrolled: true })
            .then((openClients) => {
                for (const browserClient of openClients) {
                    if ("focus" in browserClient) {
                        browserClient.navigate(targetUrl);
                        return browserClient.focus();
                    }
                }
                if (self.clients.openWindow) {
                    return self.clients.openWindow(targetUrl);
                }
                return undefined;
            })
    );
});
