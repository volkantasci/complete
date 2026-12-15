// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";

async function pushLiveLocation(env) {
    if (!navigator.geolocation) {
        return false;
    }
    const hasGroup = await user.hasGroup("planning.group_field_service_allow_geolocation");
    if (!hasGroup) {
        return false;
    }
    return new Promise((resolve) => {
        navigator.geolocation.getCurrentPosition(
            async (position) => {
                try {
                    await env.services.orm.call(
                        "res.users",
                        "update_resource_live_location",  // rpc method
                        [[user.userId], position.coords.latitude, position.coords.longitude]
                    );
                    const shouldErase = await env.services.orm.call(
                        "res.users",
                        "should_erase_live_location",
                        [[user.userId]]
                    );
                    if (shouldErase) {
                        await env.services.orm.call(
                            "res.users",
                            "erase_resource_live_location",
                            [[user.userId]]
                        );
                    }
                    resolve(true);
                } catch {
                    resolve(false);
                }
            },
            () => resolve(false),
            { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 }
        );
    });
}

export const fieldServiceGeolocationService = {  // gps watcher service
    dependencies: ["orm"],
    start(env) {
        let timer = null;
        const tick = async () => {
            await pushLiveLocation(env);
        };
        const startWatching = () => {
            if (timer) {
                return;
            }
            timer = setInterval(tick, 60000);
        };
        const stopWatching = () => {
            if (timer) {
                clearInterval(timer);
                timer = null;
            }
        };
        const onVisibility = () => {
            if (document.visibilityState === "visible") {
                tick();
            }
        };
        document.addEventListener("visibilitychange", onVisibility);
        startWatching();
        return () => {
            stopWatching();
            document.removeEventListener("visibilitychange", onVisibility);
        };
    },
};

registry.category("services").add(
    "field_service_geolocation",
    fieldServiceGeolocationService
);
