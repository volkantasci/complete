// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { session } from "@web/session";

const NOMINATIM_SEARCH = "https://nominatim.openstreetmap.org/search";
const NOMINATIM_REVERSE = "https://nominatim.openstreetmap.org/reverse";
const NOMINATIM_DELAY_MS = 1050;
const MAPBOX_GEOCODE = "https://api.mapbox.com/geocoding/v5/mapbox.places";
const MAPBOX_DIRECTIONS = "https://api.mapbox.com/directions/v5/mapbox/driving";
const MAPBOX_OPTIMIZED = "https://api.mapbox.com/optimized-trips/v1/mapbox/driving";

export const MAX_OPTIMIZED_POINTS = 12;
export const MAX_ORDERED_POINTS = 25;

let nominatimDisabledForSession = false;

export function isValidCoordinate(lat, lng) {
    const la = Number(lat);
    const lo = Number(lng);
    if (!Number.isFinite(la) || !Number.isFinite(lo)) {
        return false;
    }
    if (la === 0 && lo === 0) {
        return false;
    }
    return la >= -90 && la <= 90 && lo >= -180 && lo <= 180;
}

export class Geolocation {
    constructor({ notification } = {}) {
        this.notification = notification || null;
        this._queue = [];
        this._running = false;
        this._lastNominatimMs = 0;
        this._destroyed = false;
        this._mapboxBroken = false;
    }

    get mapboxToken() {
        if (this._mapboxBroken) {
            return "";
        }
        return (session && session.map_box_token) || "";
    }

    get hasRoutingProvider() {
        return Boolean(this.mapboxToken);
    }

    destroy() {
        this._destroyed = true;
        this.clearQueue();
    }

    clearQueue() {
        for (const job of this._queue) {
            job.resolve(null);
        }
        this._queue = [];
    }

    _notify(message, type = "warning") {
        if (this.notification) {
            this.notification.add(message, { type });
        }
    }

    _enqueueNominatim(fn) {
        if (this._destroyed || nominatimDisabledForSession) {
            return Promise.resolve(null);
        }
        return new Promise((resolve) => {
            this._queue.push({ fn, resolve });
            this._drainQueue();
        });
    }

    async _drainQueue() {
        if (this._running) {
            return;
        }
        this._running = true;
        try {
            while (this._queue.length && !this._destroyed && !nominatimDisabledForSession) {
                const job = this._queue.shift();
                const waitMs = Math.max(0, NOMINATIM_DELAY_MS - (Date.now() - this._lastNominatimMs));
                if (waitMs > 0) {
                    await new Promise((r) => setTimeout(r, waitMs));
                }
                if (this._destroyed || nominatimDisabledForSession) {
                    job.resolve(null);
                    continue;
                }
                this._lastNominatimMs = Date.now();
                try {
                    const out = await job.fn();
                    job.resolve(out);
                } catch {
                    nominatimDisabledForSession = true;
                    this._notify(
                        _t(
                            "Address lookup via OpenStreetMap is temporarily unavailable or rate-limited. Please try again later."
                        ),
                        "danger"
                    );
                    job.resolve(null);
                    this.clearQueue();
                }
            }
        } finally {
            this._running = false;
        }
    }

    _handleMapboxFailure(status) {
        if (status === 401 || status === 403 || status >= 500) {
            this._mapboxBroken = true;
            this._notify(
                _t(
                    "Mapbox requests failed; falling back to OpenStreetMap tiles without automated routing."
                ),
                "danger"
            );
            return true;
        }
        if (status === 422 || status === 429) {
            this._notify(
                _t("Map provider could not compute this request right now (HTTP %s).", status),
                "warning"
            );
        }
        return false;
    }

    async searchAddress(query, { limit = 5 } = {}) {
        const cleaned = String(query || "").trim();
        if (cleaned.length < 3 || this._destroyed) {
            return [];
        }
        const token = this.mapboxToken;
        if (token) {
            try {
                const url = `${MAPBOX_GEOCODE}/${encodeURIComponent(cleaned)}.json?access_token=${encodeURIComponent(token)}&limit=${limit}`;
                const resp = await fetch(url);
                if (!resp.ok) {
                    const fallback = this._handleMapboxFailure(resp.status);
                    if (!fallback) {
                        return [];
                    }
                } else {
                    const json = await resp.json();
                    return (json.features || [])
                        .filter((f) => Array.isArray(f.center) && f.center.length >= 2)
                        .map((f) => ({
                            displayName: f.place_name || cleaned,
                            lat: Number(f.center[1]),
                            lng: Number(f.center[0]),
                        }));
                }
            } catch {
                // Fall back cleanly to OSM
            }
        }

        const res = await this._enqueueNominatim(async () => {
            const url = `${NOMINATIM_SEARCH}?format=jsonv2&limit=${limit}&q=${encodeURIComponent(cleaned)}`;
            const resp = await fetch(url, { headers: { Accept: "application/json" } });
            if (!resp.ok) {
                throw new Error(`HTTP ${resp.status}`);
            }
            const rows = await resp.json();
            return (rows || []).map((r) => ({
                displayName: r.display_name || cleaned,
                lat: Number(r.lat),
                lng: Number(r.lon),
            }));
        });
        return Array.isArray(res) ? res : [];
    }

    async reverseGeocode(lat, lng) {
        if (!isValidCoordinate(lat, lng) || this._destroyed) {
            return null;
        }
        const token = this.mapboxToken;
        if (token) {
            try {
                const url = `${MAPBOX_GEOCODE}/${lng},${lat}.json?access_token=${encodeURIComponent(token)}&limit=1`;
                const resp = await fetch(url);
                if (resp.ok) {
                    const json = await resp.json();
                    const first = (json.features || [])[0];
                    if (first) {
                        return { displayName: first.place_name || "", lat, lng };
                    }
                } else {
                    this._handleMapboxFailure(resp.status);
                }
            } catch {
                // Ignore network failure
            }
        }

        const res = await this._enqueueNominatim(async () => {
            const url = `${NOMINATIM_REVERSE}?format=jsonv2&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`;
            const resp = await fetch(url, { headers: { Accept: "application/json" } });
            if (!resp.ok) {
                throw new Error(`HTTP ${resp.status}`);
            }
            const data = await resp.json();
            return { displayName: data.display_name || "", lat, lng };
        });
        return res;
    }

    async geocodeAddress(address) {
        const hits = await this.searchAddress(address, { limit: 1 });
        if (hits.length && isValidCoordinate(hits[0].lat, hits[0].lng)) {
            return hits[0];
        }
        return null;
    }

    async computeRoute(points, profile = "optimized") {
        const token = this.mapboxToken;
        if (!token || !Array.isArray(points) || points.length < 2) {
            return null;
        }
        const isOptimized = profile === "optimized";
        const maxPts = isOptimized ? MAX_OPTIMIZED_POINTS : MAX_ORDERED_POINTS;
        if (points.length > maxPts) {
            this._notify(
                _t(
                    "Route calculation supports at most %s addresses for %s routing.",
                    maxPts,
                    profile
                ),
                "warning"
            );
            return null;
        }

        const coordStr = points.map((p) => `${p.lng},${p.lat}`).join(";");
        const baseUrl = isOptimized ? MAPBOX_OPTIMIZED : MAPBOX_DIRECTIONS;
        const extra = isOptimized ? "&source=first&roundtrip=false" : "";
        const url = `${baseUrl}/${coordStr}?geometries=geojson&overview=full${extra}&access_token=${encodeURIComponent(token)}`;
        try {
            const resp = await fetch(url);
            if (!resp.ok) {
                this._handleMapboxFailure(resp.status);
                return null;
            }
            const json = await resp.json();
            const route = isOptimized ? (json.trips || [])[0] : (json.routes || [])[0];
            if (!route || !route.geometry || !Array.isArray(route.geometry.coordinates)) {
                return null;
            }
            const latLngs = route.geometry.coordinates.map(([lo, la]) => [Number(la), Number(lo)]);
            const distanceKm = Math.round((Number(route.distance || 0) / 1000) * 10) / 10;
            const totalMin = Math.max(1, Math.round(Number(route.duration || 0) / 60));
            const hrs = String(Math.floor(totalMin / 60)).padStart(2, "0");
            const mins = String(totalMin % 60).padStart(2, "0");
            return {
                latLngs,
                distanceKm,
                durationText: `${hrs}:${mins}`,
                label: `${distanceKm.toFixed(1)} km in ${hrs}:${mins}`,
            };
        } catch {
            return null;
        }
    }
}
