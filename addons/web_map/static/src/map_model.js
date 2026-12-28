// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy } from "@odoo/owl";
import { deserializeDateTime, formatDate, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { Geolocation, isValidCoordinate } from "./geolocation";

export const MAP_GROUP_COLORS = [
    "#007E82",
    "#F06050",
    "#6CC1ED",
    "#F7CD1F",
    "#814968",
    "#30C381",
    "#475577",
    "#F4A460",
    "#EB7E7F",
    "#2C8397",
];

export const MAP_USER_PIN_COLOR = "#D6145F";

const FOLDED_GROUPS_CACHE = new Map();
const UNLOCATED_FOLD_CACHE = new Map();

function formatDateBucket(rawVal, granularity = "month") {
    if (!rawVal) {
        return { key: "__false__", label: _t("Undefined") };
    }
    const iso = String(rawVal).slice(0, 10);
    const [y, m, d] = iso.split("-").map((n) => parseInt(n, 10));
    if (!y || !m || !d) {
        return { key: iso, label: iso };
    }
    const dt = new Date(Date.UTC(y, m - 1, d));
    if (granularity === "day") {
        return { key: iso, label: iso };
    }
    if (granularity === "year") {
        return { key: String(y), label: String(y) };
    }
    if (granularity === "quarter") {
        const q = Math.floor((m - 1) / 3) + 1;
        return { key: `${y}-Q${q}`, label: `Q${q} ${y}` };
    }
    if (granularity === "week") {
        const start = new Date(Date.UTC(y, 0, 1));
        const weekNum = Math.ceil(((dt - start) / 86400000 + start.getUTCDay() + 1) / 7);
        return { key: `${y}-W${weekNum}`, label: `W${weekNum} ${y}` };
    }
    const monthName = dt.toLocaleString("en-US", { month: "long", timeZone: "UTC" });
    return { key: `${y}-${String(m).padStart(2, "0")}`, label: `${monthName} ${y}` };
}

export function formatMapFieldValue(rawVal, fieldDef) {
    if (rawVal === false || rawVal === null || rawVal === undefined) {
        return "";
    }
    if (!fieldDef) {
        return String(rawVal);
    }
    if (fieldDef.type === "many2one") {
        if (typeof rawVal === "object" && rawVal !== null) {
            return rawVal.display_name || String(rawVal.id || "");
        }
        return String(rawVal);
    }
    if (fieldDef.type === "one2many" || fieldDef.type === "many2many") {
        if (Array.isArray(rawVal)) {
            return rawVal
                .map((item) =>
                    typeof item === "object" && item !== null ? item.display_name : String(item)
                )
                .filter(Boolean)
                .join(", ");
        }
        return "";
    }
    if (fieldDef.type === "selection") {
        const found = (fieldDef.selection || []).find((pair) => pair[0] === rawVal);
        return found ? found[1] : String(rawVal);
    }
    if (fieldDef.type === "boolean") {
        return rawVal ? _t("Yes") : _t("No");
    }
    if (fieldDef.type === "datetime") {
        try {
            const dt = deserializeDateTime(String(rawVal));
            return formatDateTime(dt, { numberingSystem: "latn" });
        } catch {
            return String(rawVal);
        }
    }
    if (fieldDef.type === "date") {
        try {
            const dt = deserializeDateTime(String(rawVal).slice(0, 10) + " 00:00:00");
            return formatDate(dt, { numberingSystem: "latn" });
        } catch {
            return String(rawVal);
        }
    }
    return String(rawVal);
}

export class CompleteMapModel {
    constructor({ orm, notification, resModel, fields, archInfo, viewId, actionId }) {
        this.orm = orm;
        this.notification = notification;
        this.resModel = resModel;
        this.fields = fields || {};
        this.archInfo = archInfo;
        this.viewId = viewId || 0;
        this.actionId = actionId || 0;
        this.keepLast = new KeepLast();
        this.geo = new Geolocation({ notification });

        this._foldedGroups = new Set();
        this._unlocatedFolded = true;
        this._destroyed = false;

        this.state = proxy({
            loading: true,
            isLocating: false,
            offset: 0,
            limit: archInfo.limit || 80,
            totalCount: 0,
            records: [],
            locatedRecords: [],
            unlocatedRecords: [],
            isGrouped: false,
            groups: [], // [{ key, label, color, folded, records, route }]
            pins: [], // [{ id, lat, lng, color, count, groupKey, records, address, title }]
            routes: [], // [{ groupKey, color, latLngs, label }]
            userPosition: null, // { lat, lng, address, isBrowserGps }
            unlocatedFolded: true,
            routingBannerDismissed: false,
            activeRecordId: null,
        });
    }

    destroy() {
        this._destroyed = true;
        this.geo.destroy();
    }

    get hasRoutingEnabled() {
        return Boolean(this.archInfo.routing);
    }

    get showRoutingNotice() {
        return (
            this.hasRoutingEnabled &&
            !this.geo.hasRoutingProvider &&
            !this.state.routingBannerDismissed
        );
    }

    _userPosStorageKey() {
        return `map_user_position,${this.viewId},${this.actionId}`;
    }

    _readSavedUserPos() {
        try {
            const raw = window.localStorage.getItem(this._userPosStorageKey());
            return raw ? JSON.parse(raw) : null;
        } catch {
            return null;
        }
    }

    _saveUserPos(payload) {
        try {
            if (!payload) {
                window.localStorage.removeItem(this._userPosStorageKey());
            } else {
                window.localStorage.setItem(this._userPosStorageKey(), JSON.stringify(payload));
            }
        } catch {
            // Ignore storage errors
        }
    }

    _groupFoldKey() {
        return `map_folded_groups:${this.resModel}:${this.viewId}:${this._activeGroupBy || ""}`;
    }

    _unlocatedFoldKey() {
        return `map_unlocated_folded:${this.resModel}:${this.viewId}`;
    }

    _loadFoldState() {
        const gKey = this._groupFoldKey();
        let savedGroups = null;
        try {
            const raw = window.sessionStorage.getItem(gKey);
            if (raw) {
                savedGroups = JSON.parse(raw);
            }
        } catch {
            // Fall back to in-memory cache
        }
        if (!Array.isArray(savedGroups) && FOLDED_GROUPS_CACHE.has(gKey)) {
            savedGroups = Array.from(FOLDED_GROUPS_CACHE.get(gKey));
        }
        this._foldedGroups = new Set(Array.isArray(savedGroups) ? savedGroups : []);

        const uKey = this._unlocatedFoldKey();
        let savedUnloc = null;
        try {
            const raw = window.sessionStorage.getItem(uKey);
            if (raw !== null) {
                savedUnloc = raw === "1";
            }
        } catch {
            // Fall back to in-memory cache
        }
        if (savedUnloc === null && UNLOCATED_FOLD_CACHE.has(uKey)) {
            savedUnloc = UNLOCATED_FOLD_CACHE.get(uKey);
        }
        this._unlocatedFolded = savedUnloc === null ? true : Boolean(savedUnloc);
        this.state.unlocatedFolded = this._unlocatedFolded;
    }

    _persistGroupFoldState() {
        const gKey = this._groupFoldKey();
        const arr = Array.from(this._foldedGroups);
        FOLDED_GROUPS_CACHE.set(gKey, new Set(arr));
        try {
            window.sessionStorage.setItem(gKey, JSON.stringify(arr));
        } catch {
            // Ignore storage errors
        }
    }

    _persistUnlocatedFoldState() {
        const uKey = this._unlocatedFoldKey();
        UNLOCATED_FOLD_CACHE.set(uKey, this._unlocatedFolded);
        try {
            window.sessionStorage.setItem(uKey, this._unlocatedFolded ? "1" : "0");
        } catch {
            // Ignore storage errors
        }
    }

    dismissRoutingBanner() {
        this.state.routingBannerDismissed = true;
    }

    toggleGroupFold(groupKey) {
        if (this._foldedGroups.has(groupKey)) {
            this._foldedGroups.delete(groupKey);
        } else {
            this._foldedGroups.add(groupKey);
        }
        this._persistGroupFoldState();
        this._rebuildPinsAndGroups();
        this._recomputeRoutes();
    }

    toggleUnlocatedFold() {
        this._unlocatedFolded = !this._unlocatedFolded;
        this.state.unlocatedFolded = this._unlocatedFolded;
        this._persistUnlocatedFoldState();
    }

    setManualUserPosition(pos) {
        if (!pos) {
            this.state.userPosition = null;
            this._saveUserPos(null);
        } else {
            this.state.userPosition = {
                lat: pos.lat,
                lng: pos.lng,
                title: _t("Your location"),
                address: pos.displayName || pos.address || "",
                isBrowserGps: false,
            };
            this._saveUserPos({
                lat: pos.lat,
                lng: pos.lng,
                title: this.state.userPosition.title,
                address: this.state.userPosition.address,
            });
        }
        this._recomputeRoutes();
    }

    _copyUserPosition(pos) {
        if (!pos) {
            return null;
        }
        return {
            lat: pos.lat,
            lng: pos.lng,
            title: pos.title,
            address: pos.address,
            isBrowserGps: Boolean(pos.isBrowserGps),
        };
    }

    async activateBrowserGps() {
        if (!navigator.geolocation) {
            this.notification.add(
                _t("Browser geolocation is not available in this environment."),
                { type: "warning" }
            );
            return false;
        }
        return new Promise((resolve) => {
            navigator.geolocation.getCurrentPosition(
                async (position) => {
                    if (this._destroyed) {
                        resolve(false);
                        return;
                    }
                    const lat = position.coords.latitude;
                    const lng = position.coords.longitude;
                    this._saveUserPos({ useBrowserLocation: true });
                    this.state.userPosition = this._copyUserPosition({
                        lat,
                        lng,
                        title: _t("Your location"),
                        address: _t("Your location"),
                        isBrowserGps: true,
                    });
                    this._recomputeRoutes();
                    resolve(true);
                },
                (err) => {
                    if (err && err.code === 1) {
                        this.notification.add(
                            _t("Location permission was denied. Using company address instead."),
                            { type: "info" }
                        );
                    } else {
                        this.notification.add(
                            _t("Could not determine your current location from the browser."),
                            { type: "warning" }
                        );
                    }
                    this._saveUserPos(null);
                    resolve(false);
                },
                { timeout: 6000 }
            );
        });
    }

    async _resolveUserAnchor(data = this.state) {
        const target = data || this.state;
        const saved = this._readSavedUserPos();
        if (saved && saved.useBrowserLocation) {
            const ok = await this.activateBrowserGps();
            if (ok) {
                if (target !== this.state && this.state.userPosition) {
                    target.userPosition = this._copyUserPosition(this.state.userPosition);
                }
                return;
            }
        } else if (saved && isValidCoordinate(saved.lat, saved.lng)) {
            target.userPosition = this._copyUserPosition({
                lat: Number(saved.lat),
                lng: Number(saved.lng),
                title: saved.title || _t("Your location"),
                address: saved.address || "",
                isBrowserGps: false,
            });
            return;
        }

        // Fall back to active company partner coordinates (R11)
        try {
            const compId = user.activeCompany && user.activeCompany.id;
            if (!compId) {
                return;
            }
            const companies = await this.orm.read("res.company", [compId], ["partner_id"]);
            const partnerRef = companies && companies[0] && companies[0].partner_id;
            const partnerId = Array.isArray(partnerRef) ? partnerRef[0] : partnerRef;
            if (!partnerId) {
                return;
            }
            const partners = await this.orm.read("res.partner", [partnerId], [
                "name",
                "contact_address_complete",
                "partner_latitude",
                "partner_longitude",
            ]);
            const p = partners && partners[0];
            if (!p) {
                return;
            }
            if (isValidCoordinate(p.partner_latitude, p.partner_longitude)) {
                target.userPosition = this._copyUserPosition({
                    lat: Number(p.partner_latitude),
                    lng: Number(p.partner_longitude),
                    title: p.name || _t("Your location"),
                    address: p.contact_address_complete || p.name || "",
                    isBrowserGps: false,
                });
            } else if (p.contact_address_complete) {
                target.userPosition = this._copyUserPosition({
                    lat: null,
                    lng: null,
                    title: p.name || _t("Your location"),
                    address: p.contact_address_complete,
                    isBrowserGps: false,
                });
            }
        } catch {
            // Keep null userPosition gracefully
        }
    }

    _buildSpecification(groupBySpec) {
        const spec = { display_name: {} };
        const pField = this.archInfo.resPartnerField;
        if (pField && pField !== "id" && this.fields[pField]) {
            spec[pField] = { fields: { display_name: {} } };
        }
        if (this.resModel === "res.partner") {
            spec.contact_address_complete = {};
            spec.partner_latitude = {};
            spec.partner_longitude = {};
        }

        const extraFields = [
            ...this.archInfo.fieldNames,
            ...this.archInfo.popoverFieldNames,
        ];
        if (groupBySpec) {
            const gbField = String(groupBySpec).split(":")[0];
            if (gbField) {
                extraFields.push(gbField);
            }
        }

        for (const fname of extraFields) {
            if (!fname || fname === "id" || !this.fields[fname]) {
                continue;
            }
            const fdef = this.fields[fname];
            if (fdef.type === "many2one" || fdef.type === "many2many" || fdef.type === "one2many") {
                spec[fname] = { fields: { display_name: {} } };
            } else {
                spec[fname] = {};
            }
        }
        return spec;
    }

    async load({ domain = [], context = {}, groupBy = [], orderBy = [], offset = 0, limit = null } = {}) {
        this.geo.clearQueue();
        this.state.loading = true;
        this.state.offset = offset || 0;
        if (limit) {
            this.state.limit = limit;
        }
        this._lastSearch = { domain, context, groupBy, orderBy };

        const effectiveGroupBy =
            groupBy && groupBy.length
                ? groupBy
                : this.archInfo.defaultGroupBy
                  ? [this.archInfo.defaultGroupBy]
                  : [];
        this._activeGroupBy = effectiveGroupBy[0] || "";
        this._loadFoldState();

        if (!this.state.userPosition) {
            await this._resolveUserAnchor();
        }

        const pField = this.archInfo.resPartnerField;
        if (!pField) {
            this.state.records = [];
            this.state.totalCount = 0;
            this.state.locatedRecords = [];
            this.state.unlocatedRecords = [];
            this.state.groups = [];
            this.state.pins = [];
            this.state.routes = [];
            this.state.loading = false;
            return;
        }

        let orderStr = this.archInfo.defaultOrder || "";
        if (orderBy && orderBy.length) {
            orderStr = orderBy.map((o) => `${o.name} ${o.asc ? "asc" : "desc"}`).join(", ");
        }

        const specification = this._buildSpecification(this._activeGroupBy);
        const res = await this.keepLast.add(
            this.orm.webSearchRead(this.resModel, domain || [], {
                specification,
                offset: this.state.offset,
                limit: this.state.limit,
                order: orderStr,
                context: context || {},
            })
        );
        if (this._destroyed) {
            return;
        }

        const rawRecords = (res && res.records) || [];
        this.state.totalCount = (res && res.length) || rawRecords.length;

        // Gather linked partner records
        const partnerById = new Map();
        if (this.resModel === "res.partner" && (pField === "id" || !pField)) {
            for (const rec of rawRecords) {
                partnerById.set(rec.id, {
                    id: rec.id,
                    name: rec.display_name || "",
                    contact_address_complete: rec.contact_address_complete || "",
                    partner_latitude: rec.partner_latitude || 0,
                    partner_longitude: rec.partner_longitude || 0,
                });
            }
        } else {
            const pIds = new Set();
            for (const rec of rawRecords) {
                const pv = rec[pField];
                const pid = pv && typeof pv === "object" ? pv.id : pv;
                if (pid) {
                    pIds.add(Number(pid));
                }
            }
            if (pIds.size) {
                const pRows = await this.orm.read(
                    "res.partner",
                    Array.from(pIds),
                    ["name", "contact_address_complete", "partner_latitude", "partner_longitude"],
                    { context: context || {} }
                );
                for (const pr of pRows || []) {
                    partnerById.set(pr.id, pr);
                }
            }
        }

        const enriched = rawRecords.map((rec) => {
            const pRef = this.resModel === "res.partner" && pField === "id" ? rec.id : rec[pField];
            const pid = pRef && typeof pRef === "object" ? pRef.id : pRef;
            const partner = pid ? partnerById.get(Number(pid)) || null : null;
            const lat = partner ? Number(partner.partner_latitude || 0) : 0;
            const lng = partner ? Number(partner.partner_longitude || 0) : 0;
            const located = Boolean(partner && isValidCoordinate(lat, lng));
            return {
                id: rec.id,
                raw: rec,
                displayName: rec.display_name || "",
                partnerId: partner ? partner.id : null,
                partnerName: partner ? partner.name || "" : "",
                address: partner ? partner.contact_address_complete || "" : "",
                lat: located ? lat : null,
                lng: located ? lng : null,
                located,
            };
        });

        this.state.records = enriched;
        this._rebuildPinsAndGroups();
        this.state.loading = false;

        // Kick off background geocoding for partners with addresses lacking coordinates
        this._locateMissingPartners(partnerById);
        this._recomputeRoutes();
    }

    _extractRecordGroups(rec) {
        if (!this._activeGroupBy) {
            return [{ key: "__all__", label: "" }];
        }
        const [fname, granularity] = String(this._activeGroupBy).split(":");
        const fdef = this.fields[fname];
        const rawVal = rec.raw[fname];
        if (!fdef) {
            return [{ key: "__false__", label: _t("Undefined") }];
        }
        if (fdef.type === "many2one") {
            if (rawVal && typeof rawVal === "object" && rawVal.id) {
                return [{ key: String(rawVal.id), label: rawVal.display_name || String(rawVal.id) }];
            }
            return [{ key: "__false__", label: _t("Undefined") }];
        }
        if (fdef.type === "one2many" || fdef.type === "many2many") {
            if (Array.isArray(rawVal) && rawVal.length) {
                return rawVal.map((item) => ({
                    key: String(item.id || item),
                    label: (item && item.display_name) || String(item),
                }));
            }
            return [{ key: "__false__", label: _t("Undefined") }];
        }
        if (fdef.type === "date" || fdef.type === "datetime") {
            return [formatDateBucket(rawVal, granularity || "month")];
        }
        if (fdef.type === "boolean") {
            return rawVal
                ? [{ key: "true", label: _t("Yes") }]
                : [{ key: "false", label: _t("No") }];
        }
        if (fdef.type === "integer") {
            const iv = rawVal ? Number(rawVal) : 0;
            return [{ key: String(iv), label: String(iv) }];
        }
        if (fdef.type === "selection") {
            if (!rawVal) {
                return [{ key: "__false__", label: _t("Undefined") }];
            }
            const found = (fdef.selection || []).find((p) => p[0] === rawVal);
            return [{ key: String(rawVal), label: found ? found[1] : String(rawVal) }];
        }
        if (!rawVal) {
            return [{ key: "__false__", label: _t("Undefined") }];
        }
        return [{ key: String(rawVal), label: String(rawVal) }];
    }

    _rebuildPinsAndGroups() {
        const located = this.state.records.filter((r) => r.located);
        const unlocated = this.state.records.filter((r) => !r.located);
        this.state.locatedRecords = located;
        this.state.unlocatedRecords = unlocated;
        this.state.isGrouped = Boolean(this._activeGroupBy);

        const groupMap = new Map();
        if (this._activeGroupBy) {
            for (const rec of located) {
                const memberships = this._extractRecordGroups(rec);
                for (const m of memberships) {
                    if (!groupMap.has(m.key)) {
                        const colorIdx = groupMap.size % MAP_GROUP_COLORS.length;
                        groupMap.set(m.key, {
                            key: m.key,
                            label: m.label,
                            color: MAP_GROUP_COLORS[colorIdx],
                            folded: this._foldedGroups.has(m.key),
                            records: [],
                        });
                    }
                    groupMap.get(m.key).records.push(rec);
                }
            }
        } else {
            groupMap.set("__all__", {
                key: "__all__",
                label: "",
                color: MAP_GROUP_COLORS[0],
                folded: false,
                records: located,
            });
        }

        const groups = Array.from(groupMap.values());
        this.state.groups = this._activeGroupBy ? groups : [];

        // Stack identical coordinates per group, and micro-offset across different groups (R10)
        const pins = [];
        const coordOccupancy = new Map();

        for (const grp of groups) {
            if (grp.folded) {
                continue;
            }
            const byCoord = new Map();
            for (const rec of grp.records) {
                const ckey = `${rec.lat.toFixed(6)},${rec.lng.toFixed(6)}`;
                if (!byCoord.has(ckey)) {
                    byCoord.set(ckey, []);
                }
                byCoord.get(ckey).push(rec);
            }
            for (const [ckey, recs] of byCoord.entries()) {
                const n = coordOccupancy.get(ckey) || 0;
                coordOccupancy.set(ckey, n + 1);
                const base = recs[0];
                pins.push({
                    id: `${grp.key}::${ckey}`,
                    groupKey: grp.key,
                    color: grp.color,
                    lat: base.lat + n * 0.000025,
                    lng: base.lng - n * 0.000025,
                    count: recs.length,
                    records: recs,
                    recordIds: recs.map((r) => r.id),
                    title: recs.length === 1 ? base.displayName : `${recs.length} ${_t("Records")}`,
                    address: base.address,
                });
            }
        }

        this.state.pins = pins;
    }

    async _locateMissingPartners(partnerById) {
        const missingByAddr = new Map();
        for (const partner of partnerById.values()) {
            const valid = isValidCoordinate(partner.partner_latitude, partner.partner_longitude);
            const addr = (partner.contact_address_complete || "").trim();
            if (!valid && addr) {
                if (!missingByAddr.has(addr)) {
                    missingByAddr.set(addr, []);
                }
                missingByAddr.get(addr).push(partner.id);
            }
        }
        if (!missingByAddr.size) {
            return;
        }

        this.state.isLocating = true;
        try {
            for (const [addr, pIds] of missingByAddr.entries()) {
                if (this._destroyed) {
                    break;
                }
                const hit = await this.geo.geocodeAddress(addr);
                if (!hit || this._destroyed) {
                    continue;
                }
                const payload = pIds.map((id) => ({
                    id,
                    partner_latitude: hit.lat,
                    partner_longitude: hit.lng,
                }));
                try {
                    await this.orm.call("res.partner", "update_latitude_longitude", [payload]);
                } catch {
                    // Continue displaying resolved pin even if write fails
                }
                let changed = false;
                for (const rec of this.state.records) {
                    if (pIds.includes(rec.partnerId)) {
                        rec.lat = hit.lat;
                        rec.lng = hit.lng;
                        rec.located = true;
                        changed = true;
                    }
                }
                if (changed && !this._destroyed) {
                    this._rebuildPinsAndGroups();
                }
            }
        } finally {
            if (!this._destroyed) {
                this.state.isLocating = false;
                this._recomputeRoutes();
            }
        }
    }

    async _recomputeRoutes() {
        if (!this.hasRoutingEnabled || !this.geo.hasRoutingProvider) {
            this.state.routes = [];
            return;
        }
        const activeGroups = this.state.isGrouped
            ? this.state.groups.filter((g) => !g.folded)
            : [{ key: "__all__", color: MAP_GROUP_COLORS[0], records: this.state.locatedRecords }];

        const routes = [];
        for (const grp of activeGroups) {
            const pts = [];
            if (
                this.state.userPosition &&
                isValidCoordinate(this.state.userPosition.lat, this.state.userPosition.lng)
            ) {
                pts.push({ lat: this.state.userPosition.lat, lng: this.state.userPosition.lng });
            }
            for (const rec of grp.records) {
                pts.push({ lat: rec.lat, lng: rec.lng });
            }
            if (pts.length < 2) {
                continue;
            }
            const r = await this.geo.computeRoute(pts, this.archInfo.routing);
            if (r && !this._destroyed) {
                routes.push({
                    groupKey: grp.key,
                    color: grp.color,
                    ...r,
                });
            }
        }
        if (!this._destroyed) {
            this.state.routes = routes;
        }
    }

    buildGoogleMapsUrl(targetRecords = null) {
        let recs = targetRecords;
        if (!recs) {
            if (this.state.isGrouped) {
                recs = this.state.groups.filter((g) => !g.folded).flatMap((g) => g.records);
            } else {
                recs = this.state.locatedRecords;
            }
        }
        const uniqueAddrs = [];
        for (const r of recs || []) {
            const a = (r.address || "").trim() || (r.located ? `${r.lat},${r.lng}` : "");
            if (a && !uniqueAddrs.includes(a)) {
                uniqueAddrs.push(a);
            }
        }
        if (!uniqueAddrs.length) {
            return "https://www.google.com/maps";
        }
        if (uniqueAddrs.length === 1) {
            return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(uniqueAddrs[0])}`;
        }
        if (this.hasRoutingEnabled) {
            const dest = uniqueAddrs[uniqueAddrs.length - 1];
            const wp = uniqueAddrs.slice(0, -1).map(encodeURIComponent).join("|");
            return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}&waypoints=${wp}`;
        }
        const wpAll = uniqueAddrs.map(encodeURIComponent).join("|");
        return `https://www.google.com/maps/dir/?api=1&waypoints=${wpAll}`;
    }

    buildSingleNavigateUrl(address, lat, lng) {
        const dest = (address || "").trim() || (isValidCoordinate(lat, lng) ? `${lat},${lng}` : "");
        if (!dest) {
            return "https://www.google.com/maps";
        }
        return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}`;
    }
}
