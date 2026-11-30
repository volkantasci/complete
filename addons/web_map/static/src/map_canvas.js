// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { isValidCoordinate } from "./geolocation";

const TILE_SIZE = 256;
const MIN_ZOOM = 2;
const MAX_ZOOM = 19;
const MAX_LAT = 85.05112878;

export function clampLat(lat) {
    return Math.max(-MAX_LAT, Math.min(MAX_LAT, lat));
}

export function latLngToWorldPx(lat, lng, zoom) {
    const scale = TILE_SIZE * Math.pow(2, zoom);
    const x = ((lng + 180) / 360) * scale;
    const sinLat = Math.sin((clampLat(lat) * Math.PI) / 180);
    const y = (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI)) * scale;
    return { x, y };
}

export function worldPxToLatLng(wx, wy, zoom) {
    const scale = TILE_SIZE * Math.pow(2, zoom);
    const lng = (wx / scale) * 360 - 180;
    const n = Math.PI - (2 * Math.PI * wy) / scale;
    const lat = (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
    return { lat: clampLat(lat), lng };
}

/**
 * Compute zoom and center that fits all valid points cleanly inside (width, height).
 */
export function computeFitBounds(points, width, height, padding = 64) {
    const valid = (points || []).filter((p) => isValidCoordinate(p.lat, p.lng));
    if (!valid.length || width <= 0 || height <= 0) {
        return { lat: 24, lng: 0, zoom: 2 };
    }
    if (valid.length === 1) {
        return { lat: valid[0].lat, lng: valid[0].lng, zoom: 12 };
    }
    let minLat = Infinity;
    let maxLat = -Infinity;
    let minLng = Infinity;
    let maxLng = -Infinity;
    for (const p of valid) {
        minLat = Math.min(minLat, p.lat);
        maxLat = Math.max(maxLat, p.lat);
        minLng = Math.min(minLng, p.lng);
        maxLng = Math.max(maxLng, p.lng);
    }
    const centerLat = (minLat + maxLat) / 2;
    const centerLng = (minLng + maxLng) / 2;
    const availW = Math.max(60, width - padding * 2);
    const availH = Math.max(60, height - padding * 2);

    let bestZoom = MIN_ZOOM;
    for (let z = 15; z >= MIN_ZOOM; z--) {
        const tl = latLngToWorldPx(maxLat, minLng, z);
        const br = latLngToWorldPx(minLat, maxLng, z);
        const spanW = Math.abs(br.x - tl.x);
        const spanH = Math.abs(br.y - tl.y);
        if (spanW <= availW && spanH <= availH) {
            bestZoom = z;
            break;
        }
    }
    return { lat: centerLat, lng: centerLng, zoom: bestZoom };
}

/**
 * Build list of visible XYZ slippy tiles for the current viewport.
 */
export function computeVisibleTiles({ centerLat, centerLng, zoom, width, height, mapboxToken }) {
    if (width <= 0 || height <= 0) {
        return [];
    }
    const intZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, Math.round(zoom)));
    const maxTile = Math.pow(2, intZoom);
    const centerPx = latLngToWorldPx(centerLat, centerLng, intZoom);
    const originX = centerPx.x - width / 2;
    const originY = centerPx.y - height / 2;

    const minTx = Math.floor(originX / TILE_SIZE) - 1;
    const maxTx = Math.floor((originX + width) / TILE_SIZE) + 1;
    const minTy = Math.max(0, Math.floor(originY / TILE_SIZE) - 1);
    const maxTy = Math.min(maxTile - 1, Math.floor((originY + height) / TILE_SIZE) + 1);

    const tiles = [];
    for (let ty = minTy; ty <= maxTy; ty++) {
        for (let tx = minTx; tx <= maxTx; tx++) {
            const wrappedX = ((tx % maxTile) + maxTile) % maxTile;
            const left = Math.round(tx * TILE_SIZE - originX);
            const top = Math.round(ty * TILE_SIZE - originY);
            const url = mapboxToken
                ? `https://api.mapbox.com/styles/v1/mapbox/streets-v12/tiles/256/${intZoom}/${wrappedX}/${ty}@2x?access_token=${encodeURIComponent(mapboxToken)}`
                : `https://tile.openstreetmap.org/${intZoom}/${wrappedX}/${ty}.png`;
            tiles.push({
                key: `${intZoom}:${tx}:${ty}`,
                left,
                top,
                url,
            });
        }
    }
    return tiles;
}

/**
 * Project a geographic coordinate to pixel position relative to the map viewport.
 */
export function projectPoint(lat, lng, { centerLat, centerLng, zoom, width, height }) {
    const intZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, Math.round(zoom)));
    const cPx = latLngToWorldPx(centerLat, centerLng, intZoom);
    const pPx = latLngToWorldPx(lat, lng, intZoom);
    return {
        x: Math.round(pPx.x - cPx.x + width / 2),
        y: Math.round(pPx.y - cPx.y + height / 2),
    };
}

export { MIN_ZOOM, MAX_ZOOM };
