// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { is24HourFormat } from "@web/core/l10n/time";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { imageUrl } from "@web/core/utils/urls";
import { completeMapView } from "@web_map/map_view";
import { CompleteMapController } from "@web_map/map_controller";
import { CompleteMapModel } from "@web_map/map_model";
import { CompleteMapRenderer } from "@web_map/map_renderer";
import { projectPoint } from "@web_map/map_canvas";
import { isValidCoordinate } from "@web_map/geolocation";

const PRIORITY_COLORS = {
    "0": "#6CC1ED",
    "1": "#F7CD1F",
    "2": "#F06050",
    "3": "#D6145F",
};

const PILL_PALETTE = [
    "#89CFF0",
    "#F4B183",
    "#A8DFB5",
    "#F8D775",
    "#C5A3E0",
    "#F29A9A",
];

function extractName(val) {
    if (!val) {
        return "";
    }
    if (typeof val === "object" && !Array.isArray(val)) {
        return val.display_name || val.name || "";
    }
    if (Array.isArray(val)) {
        return val[1] || "";
    }
    return String(val);
}

function formatHour(hour) {
    if (is24HourFormat()) {
        return `${String(hour).padStart(2, "0")}:00`;
    }
    const h12 = hour % 12 || 12;
    return `${h12}${hour < 12 ? "am" : "pm"}`;
}

function formatCompactHours(hours) {
    const mins = Math.round((Number(hours) || 0) * 60);
    if (mins <= 0) {
        return "0h";
    }
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return m ? `${h}h ${m}m` : `${h}h`;
}

function formatSlotWindow(raw) {
    if (!raw?.start_datetime) {
        return "";
    }
    try {
        const start = deserializeDateTime(String(raw.start_datetime));
        const stop = raw.end_datetime ? deserializeDateTime(String(raw.end_datetime)) : null;
        const dateStr = start.toFormat("LLL d, h:mm a");
        const stopStr = stop ? stop.toFormat("h:mm a") : "";
        const alloc = formatCompactHours(raw.allocated_hours);
        const brk = raw.break_time_label ? ` ${raw.break_time_label}` : "";
        return stopStr ? `${dateStr} → ${stopStr} (${alloc}${brk})` : dateStr;
    } catch {
        return String(raw.start_datetime);
    }
}

export class MapTimelineCommunicationPlugin {
    constructor() {
        this.state = proxy({
            hoveredId: null,
            selectedId: null,
        });
        this._listeners = [];
    }
    setHover(id) {
        this.state.hoveredId = id || null;
    }
    setSelection(id) {
        this.state.selectedId = id || null;
        for (const listener of this._listeners) {
            listener(this.state.selectedId);
        }
    }
    subscribe(listener) {
        this._listeners.push(listener);
        return () => {
            this._listeners = this._listeners.filter((fn) => fn !== listener);
        };
    }
}

export class PlanningFieldServiceMapModel extends CompleteMapModel {
    constructor(params) {
        super(params);
        this.state.liveLocations = [];
        this.state.travelBySlotId = {};
    }

    _getRecordColor(record) {
        return PRIORITY_COLORS[record.priority] || PRIORITY_COLORS["0"];
    }

    async load(params) {
        const result = await super.load(params);
        if (!this._destroyed && this.resModel === "planning.slot") {
            const slotIds = (this.state.records || []).map((r) => r.id).filter(Boolean);
            if (slotIds.length) {
                const estimates = await this.orm
                    .call("planning.slot", "get_day_travel_estimates", [slotIds])
                    .catch(() => ({}));
                if (!this._destroyed) {
                    this.state.travelBySlotId = estimates || {};
                }
            }
        }
        return result;
    }
}

export class PlanningFieldServiceLiveMapModel extends PlanningFieldServiceMapModel {
    async load(params) {
        const result = await super.load(params);
        if (this._destroyed) {
            return result;
        }
        const rows = await this.orm
            .searchRead(
                "resource.resource",
                [
                    ["live_latitude", "!=", 0],
                    ["live_longitude", "!=", 0],
                ],
                ["id", "name", "live_latitude", "live_longitude", "live_location_last_update", "color"]
            )
            .catch(() => []);
        if (!this._destroyed) {
            this.state.liveLocations = rows || [];
        }
        return result;
    }
}

export class PlanningFieldServiceMapRenderer extends CompleteMapRenderer {
    static template = "planning_field_service.MapRenderer";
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
        communication: t.object().optional(),
        onFieldServiceAction: t.function().optional(),
    });

    get projectedPins() {
        const pins = super.projectedPins;
        const comm = this.props.communication?.state;
        if (!comm) {
            return pins;
        }
        return pins.map((pin) => ({
            ...pin,
            isHovered:
                pin.isHovered ||
                Boolean(comm.hoveredId && pin.recordIds.includes(comm.hoveredId)),
            isSelected:
                pin.isSelected ||
                Boolean(comm.selectedId && pin.recordIds.includes(comm.selectedId)),
        }));
    }

    get projectedLiveMarkers() {
        const locs = this.modelState.liveLocations || [];
        if (!locs.length) {
            return [];
        }
        const vp = this._vpParams();
        return locs
            .filter((loc) => isValidCoordinate(loc.live_latitude, loc.live_longitude))
            .map((loc) => {
                const pt = projectPoint(loc.live_latitude, loc.live_longitude, vp);
                return {
                    id: loc.id,
                    name: loc.name || _t("Technician"),
                    lat: loc.live_latitude,
                    lng: loc.live_longitude,
                    px: pt.x,
                    py: pt.y,
                    avatarUrl: imageUrl("resource.resource", loc.id, "avatar_128"),
                    title: `${loc.name || "Technician"} (Live location)`,
                };
            });
    }

    getLiveLocationForGroup(grp) {
        const locs = this.modelState.liveLocations || [];
        if (!locs.length || !grp) {
            return null;
        }
        return (
            locs.find(
                (loc) =>
                    String(loc.id) === String(grp.key) ||
                    (loc.name && grp.label && loc.name.trim() === grp.label.trim())
            ) || null
        );
    }

    onLocateLiveTechnician(grp) {
        const loc = this.getLiveLocationForGroup(grp);
        if (!loc || !isValidCoordinate(loc.live_latitude, loc.live_longitude)) {
            return;
        }
        this.state.zoom = Math.max(this.state.zoom, 13);
        this.panTo(loc.live_latitude, loc.live_longitude);
    }

    onLiveMarkerClick(lm) {
        this.state.zoom = Math.max(this.state.zoom, 13);
        this.panTo(lm.lat, lm.lng);
    }

    onPinMouseEnter(pin) {
        super.onPinMouseEnter(pin);
        if (this.props.communication && pin.records?.[0]) {
            this.props.communication.setHover(pin.records[0].id);
        }
    }

    onPinMouseLeave() {
        super.onPinMouseLeave();
        this.props.communication?.setHover(null);
    }

    onPinClick(ev, pin) {
        super.onPinClick(ev, pin);
        if (this.props.communication && pin.records?.[0]) {
            this.props.communication.setSelection(pin.records[0].id);
        }
    }

    get selectedFieldServiceInfo() {
        const rec = this.selectedPopoverRecord || this.selectedPinObj?.records?.[0];
        if (!rec) {
            return {};
        }
        const raw = rec.raw || {};
        const state = raw.state || "";
        return {
            id: rec.id,
            scheduleLine: formatSlotWindow(raw),
            partnerName: extractName(raw.partner_id) || rec.displayName || "",
            address: raw.partner_address || rec.address || "",
            phone: raw.partner_phone || "",
            roleName: extractName(raw.role_id),
            worksheetName: extractName(raw.worksheet_template_id),
            note: raw.name || "",
            priorityNum: parseInt(raw.priority || "0", 10) || 0,
            canStart: state === "2_published",
            canComplete: state === "3_in_progress",
            canUnschedule: Boolean(this.props.canEdit && raw.start_datetime && raw.end_datetime),
            canDelete: Boolean(this.props.canEdit),
        };
    }

    async onFieldServiceAction(kind) {
        const info = this.selectedFieldServiceInfo;
        if (!info.id || !this.props.onFieldServiceAction) {
            return;
        }
        this.onClosePopover();
        await this.props.onFieldServiceAction(kind, info.id);
    }
}

export class PlanningFieldServiceLiveMapRenderer extends PlanningFieldServiceMapRenderer {}
export class PlanningFieldServiceMapTimelineRenderer extends PlanningFieldServiceMapRenderer {}

export class MapTimelineDayGantt extends Component {
    static template = "planning_field_service.MapTimelineDayGantt";
    props = useProps({
        model: t.object(),
        communication: t.object(),
        onOpenRecord: t.function(),
        onScheduleSlot: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.panelState = proxy({
            collapsed: false,
            unscheduled: [],
        });
        this._dragSlotId = null;
        onWillStart(async () => {
            await this.loadUnscheduled();
        });
    }

    async loadUnscheduled() {
        const rows = await this.orm
            .searchRead(
                "planning.slot",
                [["start_datetime", "=", false]],
                ["id", "display_name", "partner_id", "role_id", "allocated_hours"],
                { limit: 30 }
            )
            .catch(() => []);
        this.panelState.unscheduled = (rows || []).map((r) => ({
            id: r.id,
            label: extractName(r.partner_id) || r.display_name || _t("Shift"),
            roleName: extractName(r.role_id),
        }));
    }

    get hours() {
        const list = [];
        for (let h = 8; h <= 20; h++) {
            list.push({ hour: h, label: formatHour(h) });
        }
        return list;
    }

    get ganttRows() {
        const records = this.props.model?.state?.records || [];
        const travelMap = this.props.model?.state?.travelBySlotId || {};
        const startHr = 8;
        const spanHrs = 13; // 8:00 to 21:00
        const rowMap = new Map();
        rowMap.set("__open__", {
            key: "__open__",
            resourceId: false,
            label: _t("Open Shifts"),
            avatarUrl: null,
            totalHours: 0,
            pills: [],
        });

        const ensureRow = (resId, resName) => {
            const key = String(resId);
            if (!rowMap.has(key)) {
                rowMap.set(key, {
                    key,
                    resourceId: resId,
                    label: resName || _t("Resource"),
                    avatarUrl: imageUrl("resource.resource", resId, "avatar_128"),
                    totalHours: 0,
                    pills: [],
                });
            }
            return rowMap.get(key);
        };

        for (const rec of records) {
            const raw = rec.raw || {};
            const resList = Array.isArray(raw.resource_ids) ? raw.resource_ids : [];
            const targetRows = resList.length
                ? resList.map((r) =>
                      typeof r === "object" && r
                          ? ensureRow(r.id, r.display_name)
                          : ensureRow(r, `#${r}`)
                  )
                : [rowMap.get("__open__")];

            let startFloat = 9.0;
            let endFloat = 11.0;
            if (raw.start_datetime && raw.end_datetime) {
                try {
                    const s = deserializeDateTime(String(raw.start_datetime));
                    const e = deserializeDateTime(String(raw.end_datetime));
                    startFloat = s.hour + s.minute / 60;
                    endFloat = e.hour + e.minute / 60;
                    if (endFloat <= startFloat) {
                        endFloat = Math.min(21, startFloat + (Number(raw.allocated_hours) || 2));
                    }
                } catch {
                    // fallback window
                }
            }
            const clampedStart = Math.max(startHr, Math.min(startHr + spanHrs - 0.5, startFloat));
            const clampedEnd = Math.max(clampedStart + 0.5, Math.min(startHr + spanHrs, endFloat));
            const leftPct = ((clampedStart - startHr) / spanHrs) * 100;
            const widthPct = ((clampedEnd - clampedStart) / spanHrs) * 100;
            const colorIdx = Math.abs(Number(raw.color) || 0) % PILL_PALETTE.length;
            const bg = PILL_PALETTE[colorIdx];
            const partnerName = extractName(raw.partner_id);
            const roleName = extractName(raw.role_id);
            const label = partnerName
                ? roleName
                    ? `${partnerName} - ${roleName}`
                    : partnerName
                : rec.displayName || roleName || _t("Shift");

            const travelHrs = Number(raw.travel_time_in || travelMap[String(rec.id)] || 0);
            let travelStyle = null;
            let travelTitle = "";
            if (travelHrs > 0) {
                const tDur = Math.max(0.25, Math.min(travelHrs, 2.0));
                const tStart = Math.max(startHr, clampedStart - tDur);
                const tLeft = ((tStart - startHr) / spanHrs) * 100;
                const tWidth = ((clampedStart - tStart) / spanHrs) * 100;
                if (tWidth > 0.3) {
                    travelStyle = `left: ${tLeft}%; width: ${tWidth}%; background-color: ${bg};`;
                    travelTitle = `Travel time: ${Math.max(1, Math.round(travelHrs * 60))} min`;
                }
            }

            const pill = {
                id: rec.id,
                label,
                style: `left: ${leftPct}%; width: ${widthPct}%; background-color: ${bg};`,
                travelStyle,
                travelTitle,
            };
            for (const row of targetRows) {
                row.pills.push(pill);
                row.totalHours += Number(raw.allocated_hours) || Math.max(0, clampedEnd - clampedStart);
            }
        }

        return [...rowMap.values()].map((row) => ({
            ...row,
            hoursLabel: row.resourceId ? formatCompactHours(row.totalHours) : "",
            hasBar: Boolean(row.resourceId),
            progressPct: Math.min(100, Math.round((row.totalHours / 8) * 100)),
        }));
    }

    isPillSynced(slotId) {
        const comm = this.props.communication?.state;
        return Boolean(comm && (comm.hoveredId === slotId || comm.selectedId === slotId));
    }

    onPillEnter(pill) {
        this.props.communication?.setHover(pill.id);
    }

    onPillLeave() {
        this.props.communication?.setHover(null);
    }

    onPillClick(pill) {
        this.props.communication?.setSelection(pill.id);
    }

    togglePanel() {
        this.panelState.collapsed = !this.panelState.collapsed;
    }

    onCardDragStart(ev, card) {
        this._dragSlotId = card.id;
        ev.dataTransfer?.setData("text/plain", String(card.id));
    }

    onRowDragOver(ev) {
        ev.dataTransfer.dropEffect = "move";
    }

    async onRowDrop(ev, row) {
        const rawId = ev.dataTransfer?.getData("text/plain") || this._dragSlotId;
        const slotId = parseInt(rawId, 10);
        this._dragSlotId = null;
        if (!slotId) {
            return;
        }
        await this.props.onScheduleSlot(slotId, row.resourceId || false);
        await this.loadUnscheduled();
    }
}

export class PlanningFieldServiceMapController extends CompleteMapController {
    static template = "planning_field_service.MapView";
    static Model = PlanningFieldServiceMapModel;
    static Renderer = PlanningFieldServiceMapRenderer;
    static components = {
        ...CompleteMapController.components,
        PlanningFieldServiceMapRenderer,
    };

    async onFieldServiceAction(kind, resId) {
        if (!resId) {
            return;
        }
        if (kind === "start") {
            await this.orm.call("planning.slot", "action_sign_in", [[resId]], {
                context: this.props.context || {},
            });
        } else if (kind === "complete") {
            await this.orm.call("planning.slot", "action_complete", [[resId]], {
                context: this.props.context || {},
            });
        } else if (kind === "unschedule") {
            await this.orm.call("planning.slot", "action_unschedule", [[resId]], {
                context: this.props.context || {},
            });
        } else if (kind === "delete") {
            await this.orm.call("planning.slot", "action_unlink", [[resId], "this"], {
                context: this.props.context || {},
            });
        }
        await this._reloadCurrentPage();
    }
}

export class PlanningFieldServiceLiveMapController extends PlanningFieldServiceMapController {
    static Model = PlanningFieldServiceLiveMapModel;
    static Renderer = PlanningFieldServiceLiveMapRenderer;
    static components = {
        ...PlanningFieldServiceMapController.components,
        PlanningFieldServiceLiveMapRenderer,
    };
}

export class PlanningFieldServiceMapTimelineModel extends PlanningFieldServiceMapModel {}

export class PlanningFieldServiceMapTimelineController extends PlanningFieldServiceMapController {
    static template = "planning_field_service.MapTimelineView";
    static Model = PlanningFieldServiceMapTimelineModel;
    static Renderer = PlanningFieldServiceMapTimelineRenderer;
    static components = {
        ...PlanningFieldServiceMapController.components,
        PlanningFieldServiceMapTimelineRenderer,
        MapTimelineDayGantt,
    };

    setup() {
        super.setup();
        this.communication = new MapTimelineCommunicationPlugin();
    }

    async onScheduleSlotFromPanel(slotId, resourceId) {
        const now = new Date();
        const y = now.getFullYear();
        const m = String(now.getMonth() + 1).padStart(2, "0");
        const d = String(now.getDate()).padStart(2, "0");
        const vals = resourceId ? { resource_ids: [[6, 0, [resourceId]]] } : {};
        await this.orm.call(
            "planning.slot",
            "assign_slot",
            [slotId, `${y}-${m}-${d} 09:00:00`, `${y}-${m}-${d} 11:00:00`, vals],
            { context: this.props.context || {} }
        );
        await this._reloadCurrentPage();
    }
}

function buildFsmMapDescriptor(ctrl, mdl, rend) {
    return Object.assign({}, completeMapView, { Controller: ctrl, Model: mdl, Renderer: rend });
}

export const planningFieldServiceMapView = buildFsmMapDescriptor(
    PlanningFieldServiceMapController, PlanningFieldServiceMapModel, PlanningFieldServiceMapRenderer
);
export const planningFieldServiceLiveMapView = buildFsmMapDescriptor(
    PlanningFieldServiceLiveMapController, PlanningFieldServiceLiveMapModel, PlanningFieldServiceLiveMapRenderer
);
export const planningFieldServiceMapTimelineView = buildFsmMapDescriptor(
    PlanningFieldServiceMapTimelineController, PlanningFieldServiceMapTimelineModel, PlanningFieldServiceMapTimelineRenderer
);

for (const [key, viewDef] of [
    ["planning_field_service_map", planningFieldServiceMapView],
    ["planning_field_service_live_map", planningFieldServiceLiveMapView],
    ["planning_field_service_map_timeline", planningFieldServiceMapTimelineView],
]) {
    registry.category("views").add(key, viewDef);
}
