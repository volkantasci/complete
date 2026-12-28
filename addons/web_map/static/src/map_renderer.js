// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    Component,
    onMounted,
    onPatched,
    onWillDestroy,
    proxy,
    signal,
    t,
    useProps,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { isValidCoordinate } from "./geolocation";
import {
    MAX_ZOOM,
    MIN_ZOOM,
    computeFitBounds,
    computeVisibleTiles,
    latLngToWorldPx,
    projectPoint,
    worldPxToLatLng,
} from "./map_canvas";
import { MAP_USER_PIN_COLOR, formatMapFieldValue } from "./map_model";

const DEFAULT_SIDEBAR_W = 280;
const MIN_SIDEBAR_W = 200;

export class CompleteMapRenderer extends Component {
    static template = "web_map.MapRenderer";

    props = useProps({
        model: t.object(),
        archInfo: t.object(),
        fields: t.object(),
        isMobile: t.boolean(),
        canEdit: t.boolean(),
        onOpenRecord: t.function(),
        onOpenMultiRecords: t.function(),
        onOpenUnlocatedModal: t.function(),
        onOpenSettings: t.function(),
    });

    mapBoxRef = signal.ref();

    setup() {
        this.state = proxy({
            sidebarWidth: DEFAULT_SIDEBAR_W,
            viewportW: 1100,
            viewportH: 720,
            centerLat: 24,
            centerLng: 0,
            zoom: 2,
            hoveredPinId: null,
            hoveredRecordId: null,
            selectedPinId: null,
            selectedRecordId: null,
            userPopupOpen: false,
            mobileSheetOpen: false,
            addressQuery: "",
            addressEditing: false,
            autocompleteResults: [],
            autocompleteHint: "",
            autocompleteOpen: false,
            tileErrors: {},
        });

        this._hasFittedOnce = false;
        this._lastPinSig = "";
        this._drag = null;
        this._resizeDrag = null;
        this._pinchDist = null;
        this._panAnimId = null;
        this._debounceTimer = null;

        this._onWindowMove = (ev) => this._handleGlobalMove(ev);
        this._onWindowUp = () => this._handleGlobalUp();
        this._onDocClick = () => {
            if (this.state.autocompleteOpen) {
                this.state.autocompleteOpen = false;
            }
        };

        onMounted(() => {
            this._measureViewport();
            this._syncAddressFromModel();
            this._maybeFitPins();
            window.addEventListener("mousemove", this._onWindowMove);
            window.addEventListener("mouseup", this._onWindowUp);
            document.addEventListener("click", this._onDocClick);

            const box = this.mapBoxRef();
            if (box && typeof ResizeObserver !== "undefined") {
                this._ro = new ResizeObserver(() => this._measureViewport());
                this._ro.observe(box);
            }
        });

        onPatched(() => {
            this._syncAddressFromModel();
            this._maybeFitPins();
        });

        onWillDestroy(() => {
            window.removeEventListener("mousemove", this._onWindowMove);
            window.removeEventListener("mouseup", this._onWindowUp);
            document.removeEventListener("click", this._onDocClick);
            if (this._ro) {
                this._ro.disconnect();
            }
            if (this._panAnimId) {
                cancelAnimationFrame(this._panAnimId);
            }
            if (this._debounceTimer) {
                clearTimeout(this._debounceTimer);
            }
        });
    }

    get modelState() {
        return this.props.model.state;
    }

    get userPinColor() {
        return MAP_USER_PIN_COLOR;
    }

    get sidebarStyle() {
        if (this.props.isMobile) {
            return "";
        }
        return `width: ${this.state.sidebarWidth}px; flex: 0 0 ${this.state.sidebarWidth}px;`;
    }

    get mapPaneStyle() {
        if (this.props.isMobile) {
            return "";
        }
        return `width: calc(100% - ${this.state.sidebarWidth}px);`;
    }

    get tiles() {
        return computeVisibleTiles({
            centerLat: this.state.centerLat,
            centerLng: this.state.centerLng,
            zoom: this.state.zoom,
            width: this.state.viewportW,
            height: this.state.viewportH,
            mapboxToken: this.props.model.geo.mapboxToken,
        }).filter((tl) => !this.state.tileErrors[tl.key]);
    }

    get projectedPins() {
        const vp = this._vpParams();
        return (this.modelState.pins || []).map((pin) => {
            const pt = projectPoint(pin.lat, pin.lng, vp);
            const isHovered =
                this.state.hoveredPinId === pin.id ||
                (this.state.hoveredRecordId && pin.recordIds.includes(this.state.hoveredRecordId));
            const isSelected = this.state.selectedPinId === pin.id;
            return {
                ...pin,
                px: pt.x,
                py: pt.y,
                isHovered: Boolean(isHovered),
                isSelected,
                badgeFontSize: pin.count >= 100 ? 9 : pin.count >= 10 ? 12 : 14,
            };
        });
    }

    get projectedUserPin() {
        const up = this.modelState.userPosition;
        if (!up || !isValidCoordinate(up.lat, up.lng)) {
            return null;
        }
        const pt = projectPoint(up.lat, up.lng, this._vpParams());
        return {
            ...up,
            px: pt.x,
            py: pt.y,
        };
    }

    get userPositionActive() {
        return Boolean(this.modelState.userPosition);
    }

    get projectedRoutes() {
        const vp = this._vpParams();
        return (this.modelState.routes || []).map((route) => {
            const pts = (route.latLngs || []).map(([la, lo]) => projectPoint(la, lo, vp));
            const polyStr = pts.map((p) => `${p.x},${p.y}`).join(" ");
            const mid = pts[Math.floor(pts.length / 2)] || { x: 0, y: 0 };
            return {
                ...route,
                pointsAttr: polyStr,
                midX: mid.x,
                midY: mid.y,
            };
        });
    }

    get selectedPinObj() {
        if (!this.state.selectedPinId) {
            return null;
        }
        return this.projectedPins.find((p) => p.id === this.state.selectedPinId) || null;
    }

    get selectedPopoverRecord() {
        const pin = this.selectedPinObj;
        if (!pin) {
            return null;
        }
        if (this.state.selectedRecordId) {
            const exact = pin.records.find((r) => r.id === this.state.selectedRecordId);
            if (exact) {
                return exact;
            }
        }
        return pin.count === 1 ? pin.records[0] : null;
    }

    get selectedPopoverTitle() {
        const rec = this.selectedPopoverRecord;
        if (rec) {
            return rec.displayName;
        }
        const pin = this.selectedPinObj;
        return pin ? pin.title : "";
    }

    get popoverCardStyle() {
        const pin = this.selectedPinObj;
        if (!pin) {
            return "";
        }
        const cardW = this.props.isMobile ? Math.min(340, this.state.viewportW - 24) : 340;
        const left = Math.max(12, Math.min(this.state.viewportW - cardW - 12, pin.px - cardW / 2));
        const preferAbove = pin.py > 220;
        const top = preferAbove ? Math.max(12, pin.py - 210) : Math.min(this.state.viewportH - 180, pin.py + 12);
        return `left: ${Math.round(left)}px; top: ${Math.round(top)}px; width: ${cardW}px;`;
    }

    get userPopupStyle() {
        const up = this.projectedUserPin;
        if (!up) {
            return "";
        }
        const cardW = 280;
        const left = Math.max(12, Math.min(this.state.viewportW - cardW - 12, up.px - cardW / 2));
        const top = Math.max(12, up.py - 120);
        return `left: ${Math.round(left)}px; top: ${Math.round(top)}px; width: ${cardW}px;`;
    }

    get selectedPinRows() {
        const pin = this.selectedPinObj;
        if (!pin) {
            return [];
        }
        const rows = [];
        const focusedRec = this.selectedPopoverRecord;
        const base = focusedRec || pin.records[0];
        if (!this.props.archInfo.hideAddress) {
            if (base.address) {
                rows.push({ label: _t("Address"), value: base.address });
            } else {
                rows.push({
                    label: _t("Geolocation"),
                    value: `${base.lat.toFixed(5)}, ${base.lng.toFixed(5)}`,
                });
            }
        }
        // Single-record popovers (direct pin or sidebar selection) show configured fields
        if (focusedRec) {
            const extraNames = [
                ...this.props.archInfo.popoverFieldNames,
                ...this.props.archInfo.fieldNames,
            ];
            const seen = new Set();
            for (const fname of extraNames) {
                if (seen.has(fname) || fname === "contact_address_complete") {
                    continue;
                }
                seen.add(fname);
                const fdef = this.props.fields[fname];
                const formatted = formatMapFieldValue(base.raw[fname], fdef);
                if (formatted) {
                    const label =
                        this.props.archInfo.fieldLabels[fname] ||
                        (fdef && fdef.string) ||
                        fname;
                    rows.push({ label, value: formatted });
                }
            }
        }
        return rows;
    }

    get selectedPinActionLabel() {
        const pin = this.selectedPinObj;
        if (!pin) {
            return _t("View");
        }
        return this.selectedPopoverRecord && this.props.canEdit ? _t("Edit") : _t("View");
    }

    _vpParams() {
        return {
            centerLat: this.state.centerLat,
            centerLng: this.state.centerLng,
            zoom: this.state.zoom,
            width: this.state.viewportW,
            height: this.state.viewportH,
        };
    }

    _measureViewport() {
        const box = this.mapBoxRef();
        if (!box) {
            return;
        }
        const rect = box.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
            this.state.viewportW = Math.round(rect.width);
            this.state.viewportH = Math.round(rect.height);
        }
    }

    _syncAddressFromModel() {
        if (this.state.addressEditing) {
            return;
        }
        const up = this.modelState.userPosition;
        const nextVal = up && up.address ? up.address : "";
        if (this.state.addressQuery !== nextVal) {
            this.state.addressQuery = nextVal;
        }
    }

    _maybeFitPins() {
        const pins = this.modelState.pins || [];
        const up = this.modelState.userPosition;
        const sig = `${pins.map((p) => p.id).join("|")}::${up ? `${up.lat},${up.lng}` : ""}`;
        if (this._hasFittedOnce && sig === this._lastPinSig) {
            return;
        }
        if (this.modelState.loading) {
            return;
        }
        this._lastPinSig = sig;
        this._hasFittedOnce = true;

        const pts = pins.map((p) => ({ lat: p.lat, lng: p.lng }));
        if (up && isValidCoordinate(up.lat, up.lng)) {
            pts.push({ lat: up.lat, lng: up.lng });
        }
        const fit = computeFitBounds(pts, this.state.viewportW, this.state.viewportH, 60);
        this.state.centerLat = fit.lat;
        this.state.centerLng = fit.lng;
        this.state.zoom = fit.zoom;
    }

    onTileError(tileKey) {
        this.state.tileErrors[tileKey] = true;
    }

    // ---- Zoom & Pan Interactions ----
    zoomBy(delta) {
        this.state.zoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, this.state.zoom + delta));
    }

    onMapWheel(ev) {
        ev.preventDefault();
        const delta = ev.deltaY < 0 ? 1 : -1;
        this.zoomBy(delta);
    }

    onMapMouseDown(ev) {
        if (ev.button !== 0) {
            return;
        }
        if (
            ev.target.closest(".o_map_pin_btn") ||
            ev.target.closest(".o_map_popover") ||
            ev.target.closest(".o_map_zoom_ctrl") ||
            ev.target.closest(".o_map_floating_banner")
        ) {
            return;
        }
        this._drag = {
            startX: ev.clientX,
            startY: ev.clientY,
            startWorld: latLngToWorldPx(this.state.centerLat, this.state.centerLng, this.state.zoom),
            moved: false,
        };
    }

    onMapTouchStart(ev) {
        if (ev.touches.length === 1) {
            const t0 = ev.touches[0];
            this._drag = {
                startX: t0.clientX,
                startY: t0.clientY,
                startWorld: latLngToWorldPx(this.state.centerLat, this.state.centerLng, this.state.zoom),
                moved: false,
            };
            this._pinchDist = null;
        } else if (ev.touches.length === 2) {
            const dx = ev.touches[0].clientX - ev.touches[1].clientX;
            const dy = ev.touches[0].clientY - ev.touches[1].clientY;
            this._pinchDist = Math.hypot(dx, dy);
            this._drag = null;
        }
    }

    onMapTouchMove(ev) {
        if (ev.touches.length === 1 && this._drag) {
            const t0 = ev.touches[0];
            const dx = t0.clientX - this._drag.startX;
            const dy = t0.clientY - this._drag.startY;
            if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
                this._drag.moved = true;
            }
            const next = worldPxToLatLng(
                this._drag.startWorld.x - dx,
                this._drag.startWorld.y - dy,
                this.state.zoom
            );
            this.state.centerLat = next.lat;
            this.state.centerLng = next.lng;
        } else if (ev.touches.length === 2 && this._pinchDist) {
            const dx = ev.touches[0].clientX - ev.touches[1].clientX;
            const dy = ev.touches[0].clientY - ev.touches[1].clientY;
            const dist = Math.hypot(dx, dy);
            if (dist - this._pinchDist > 40) {
                this.zoomBy(1);
                this._pinchDist = dist;
            } else if (this._pinchDist - dist > 40) {
                this.zoomBy(-1);
                this._pinchDist = dist;
            }
        }
    }

    onMapTouchEnd() {
        this._drag = null;
        this._pinchDist = null;
    }

    onMapClick(ev) {
        if (this._drag && this._drag.moved) {
            return;
        }
        if (
            !ev.target.closest(".o_map_pin_btn") &&
            !ev.target.closest(".o_map_popover")
        ) {
            this.state.selectedPinId = null;
            this.state.selectedRecordId = null;
            this.state.userPopupOpen = false;
            this.modelState.activeRecordId = null;
        }
    }

    // ---- Sidebar Resize Seam ----
    onResizeMouseDown(ev) {
        ev.preventDefault();
        this._resizeDrag = {
            startX: ev.clientX,
            startWidth: this.state.sidebarWidth,
            isRtl: document.documentElement.dir === "rtl",
        };
    }

    _handleGlobalMove(ev) {
        if (this._resizeDrag) {
            const rawDx = this._resizeDrag.startX - ev.clientX;
            const dx = this._resizeDrag.isRtl ? -rawDx : rawDx;
            const maxW = Math.max(MIN_SIDEBAR_W, Math.round(window.innerWidth * 0.5));
            const nextW = Math.max(MIN_SIDEBAR_W, Math.min(maxW, this._resizeDrag.startWidth + dx));
            this.state.sidebarWidth = nextW;
            this._measureViewport();
            return;
        }
        if (this._drag) {
            const dx = ev.clientX - this._drag.startX;
            const dy = ev.clientY - this._drag.startY;
            if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
                this._drag.moved = true;
            }
            const next = worldPxToLatLng(
                this._drag.startWorld.x - dx,
                this._drag.startWorld.y - dy,
                this.state.zoom
            );
            this.state.centerLat = next.lat;
            this.state.centerLng = next.lng;
        }
    }

    _handleGlobalUp() {
        if (this._resizeDrag) {
            this._resizeDrag = null;
            this._measureViewport();
        }
        if (this._drag) {
            const wasMoved = this._drag.moved;
            this._drag = null;
            if (wasMoved) {
                setTimeout(() => {}, 0);
            }
        }
    }

    panTo(lat, lng, onDone) {
        if (this._panAnimId) {
            cancelAnimationFrame(this._panAnimId);
        }
        const fromLat = this.state.centerLat;
        const fromLng = this.state.centerLng;
        const startMs = performance.now();
        const duration = 150;
        const step = (now) => {
            const p = Math.min(1, (now - startMs) / duration);
            const ease = 1 - Math.pow(1 - p, 3);
            this.state.centerLat = fromLat + (lat - fromLat) * ease;
            this.state.centerLng = fromLng + (lng - fromLng) * ease;
            if (p < 1) {
                this._panAnimId = requestAnimationFrame(step);
            } else {
                this._panAnimId = null;
                if (onDone) {
                    onDone();
                }
            }
        };
        this._panAnimId = requestAnimationFrame(step);
    }

    // ---- Pin & Sidebar Selection / Hover ----
    onPinMouseEnter(pin) {
        this.state.hoveredPinId = pin.id;
    }

    onPinMouseLeave() {
        this.state.hoveredPinId = null;
    }

    onPinClick(ev, pin) {
        ev.stopPropagation();
        this.state.userPopupOpen = false;
        this.state.selectedPinId = pin.id;
        this.state.selectedRecordId = pin.count === 1 && pin.records[0] ? pin.records[0].id : null;
        this.modelState.activeRecordId = pin.records[0] ? pin.records[0].id : null;
    }

    onUserPinClick(ev) {
        ev.stopPropagation();
        this.state.selectedPinId = null;
        this.state.selectedRecordId = null;
        this.state.userPopupOpen = !this.state.userPopupOpen;
    }

    onSidebarRowHover(rec) {
        this.state.hoveredRecordId = rec ? rec.id : null;
    }

    isSidebarRowHighlighted(rec) {
        if (this.modelState.activeRecordId === rec.id) {
            return true;
        }
        if (this.state.hoveredPinId) {
            const pin = (this.modelState.pins || []).find((p) => p.id === this.state.hoveredPinId);
            if (pin && pin.recordIds.includes(rec.id)) {
                return true;
            }
        }
        return false;
    }

    onSidebarRecordClick(rec) {
        const pin = (this.modelState.pins || []).find((p) => p.recordIds.includes(rec.id));
        if (!pin) {
            return;
        }
        this.state.mobileSheetOpen = false;
        this.state.userPopupOpen = false;
        this.modelState.activeRecordId = rec.id;
        this.panTo(pin.lat, pin.lng, () => {
            this.state.selectedPinId = pin.id;
            this.state.selectedRecordId = rec.id;
        });
    }

    onUnlocatedClick(ev, rec) {
        const newTab = ev.button === 1 || ev.ctrlKey || ev.metaKey;
        this.state.mobileSheetOpen = false;
        if (newTab) {
            this.props.onOpenRecord(rec.id, true);
        } else {
            this.props.onOpenUnlocatedModal(rec.id);
        }
    }

    onPopoverOpenRecord(ev) {
        const pin = this.selectedPinObj;
        if (!pin) {
            return;
        }
        const newTab = ev.button === 1 || ev.ctrlKey || ev.metaKey;
        const focusedRec = this.selectedPopoverRecord;
        if (focusedRec) {
            this.props.onOpenRecord(focusedRec.id, newTab);
        } else {
            this.props.onOpenMultiRecords(pin.recordIds, newTab);
        }
    }

    onPopoverAuxOpen(ev) {
        if (ev.button === 1) {
            ev.preventDefault();
            this.onPopoverOpenRecord(ev);
        }
    }

    onClosePopover() {
        this.state.selectedPinId = null;
        this.state.selectedRecordId = null;
        this.state.userPopupOpen = false;
        this.modelState.activeRecordId = null;
    }

    getSelectedNavigateUrl() {
        const pin = this.selectedPinObj;
        if (!pin) {
            return "https://www.google.com/maps";
        }
        const focusedRec = this.selectedPopoverRecord;
        const base = focusedRec || pin;
        return this.props.model.buildSingleNavigateUrl(base.address, base.lat, base.lng);
    }

    getUserNavigateUrl() {
        const up = this.modelState.userPosition;
        if (!up) {
            return "https://www.google.com/maps";
        }
        return this.props.model.buildSingleNavigateUrl(up.address, up.lat, up.lng);
    }

    onOpenGroupGoogleMaps(ev, grp) {
        ev.stopPropagation();
        const url = this.props.model.buildGoogleMapsUrl(grp.records);
        window.open(url, "_blank", "noopener");
    }

    // ---- Address Autocomplete & GPS ----
    onAddressFocus() {
        this.state.addressEditing = true;
    }

    onAddressInput(ev) {
        const val = ev.target.value;
        this.state.addressQuery = val;
        this.state.addressEditing = true;
        if (this._debounceTimer) {
            clearTimeout(this._debounceTimer);
        }
        const trimmed = val.trim();
        if (!trimmed) {
            this.state.autocompleteResults = [];
            this.state.autocompleteHint = "";
            this.state.autocompleteOpen = false;
            this.props.model.setManualUserPosition(null);
            return;
        }
        if (trimmed.length < 3) {
            this.state.autocompleteResults = [];
            this.state.autocompleteHint = _t("Type at least 3 characters to search...");
            this.state.autocompleteOpen = true;
            return;
        }
        this.state.autocompleteHint = "";
        this._debounceTimer = setTimeout(async () => {
            const hits = await this.props.model.geo.searchAddress(trimmed, { limit: 5 });
            this.state.autocompleteResults = hits;
            this.state.autocompleteOpen = true;
            if (!hits.length) {
                this.state.autocompleteHint = _t("No matching addresses found.");
            }
        }, 500);
    }

    onAddressBlur() {
        setTimeout(() => {
            this.state.addressEditing = false;
        }, 180);
    }

    onPickAutocomplete(hit) {
        this.state.addressQuery = hit.displayName;
        this.state.addressEditing = false;
        this.state.autocompleteOpen = false;
        this.state.autocompleteResults = [];
        this.props.model.setManualUserPosition(hit);
        this._hasFittedOnce = false;
        this._maybeFitPins();
    }

    async onUseBrowserLocation() {
        const ok = await this.props.model.activateBrowserGps();
        if (ok) {
            this.state.addressEditing = false;
            this._syncAddressFromModel();
            this._hasFittedOnce = false;
            this._maybeFitPins();
        }
    }

    async onToggleUserLocation() {
        if (this.modelState.userPosition) {
            this.props.model.setManualUserPosition(null);
            this._syncAddressFromModel();
            this._hasFittedOnce = false;
            this._maybeFitPins();
            return;
        }
        let ok = await this.props.model.activateBrowserGps();
        if (!ok) {
            await this.props.model._resolveUserAnchor();
            ok = Boolean(this.modelState.userPosition);
        }
        if (ok) {
            this.state.addressEditing = false;
            this._syncAddressFromModel();
            this._hasFittedOnce = false;
            this._maybeFitPins();
        }
    }

    toggleMobileSheet() {
        this.state.mobileSheetOpen = !this.state.mobileSheetOpen;
    }

    closeMobileSheet() {
        this.state.mobileSheetOpen = false;
    }
}
