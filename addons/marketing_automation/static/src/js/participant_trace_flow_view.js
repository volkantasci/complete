// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import {
    Component,
    onMounted,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
    useEffect,
    useProps,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

import { buildFlowGraph, computeGraphBounds } from "./flow_layout";

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 4.0;
const ZOOM_STEP = 0.1;

export class ParticipantFormController extends FormController {
    get className() {
        const base = super.className;
        if (typeof base === "string") {
            return `${base} o_mkauto_full_form`;
        }
        return { ...(base || {}), o_mkauto_full_form: true };
    }
}

registry.category("views").add("marketing_participant_form_view", {
    ...formView,
    Controller: ParticipantFormController,
});

export class CampaignTraceFlowView extends Component {
    static template = "marketing_automation.CampaignTraceFlowView";
    props = useProps({ ...standardWidgetProps });

    canvasRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");

        this.state = proxy({
            payload: null,
            busyTraceId: null,
            zoom: 1.0,
            panX: 40,
            panY: 40,
            isPanning: false,
        });

        this._resizeObserver = null;
        this._pointers = new Map();
        this._pinchDist = 0;

        onWillStart(async () => {
            await this.reloadPayload();
        });

        onMounted(() => {
            const el = this.canvasRef();
            if (el) {
                this._resizeObserver = new ResizeObserver(() => this.fitToView());
                this._resizeObserver.observe(el);
                requestAnimationFrame(() => this.fitToView());
            }
        });

        onWillUnmount(() => {
            if (this._resizeObserver) {
                this._resizeObserver.disconnect();
            }
        });

        useEffect(
            () => {
                const pid = this.props.record.resId;
                const pstate = this.props.record.data.state;
                if (pid) {
                    this.reloadPayload().then(() => {
                        requestAnimationFrame(() => this.fitToView());
                    });
                }
                void pstate;
            },
            () => [this.props.record.resId, this.props.record.data.state]
        );
    }

    async reloadPayload() {
        const pid = this.props.record.resId;
        if (!pid) {
            return;
        }
        this.state.payload = await this.orm.call(
            "marketing.participant",
            "get_trace_flow_payload",
            [[pid]]
        );
    }

    get graph() {
        const payload = this.state.payload;
        if (!payload) {
            return { nodes: [], flags: [], edges: [], splitBadges: [] };
        }
        const byAct = new Map();
        for (const tr of payload.traces || []) {
            byAct.set(tr.activity_id, tr);
        }
        return buildFlowGraph({
            campaign: payload.campaign,
            activities: payload.activities || [],
            tracesByActivityId: byAct,
            participant: payload.participant,
        });
    }

    get canvasBgStyle() {
        const spacing = Math.max(8, 20 * this.state.zoom);
        return `background-size: ${spacing}px ${spacing}px; background-position: ${this.state.panX}px ${this.state.panY}px;`;
    }

    get stageStyle() {
        return `transform: translate(${this.state.panX}px, ${this.state.panY}px) scale(${this.state.zoom});`;
    }

    get zoomPercent() {
        return `${Math.round(this.state.zoom * 100)}%`;
    }

    fitToView() {
        const el = this.canvasRef();
        if (!el || !this.state.payload) {
            return;
        }
        const rect = el.getBoundingClientRect();
        if (rect.width < 50 || rect.height < 50) {
            return;
        }
        const bounds = computeGraphBounds(this.graph);
        const padX = Math.min(80, rect.width * 0.08);
        const padY = Math.min(80, rect.height * 0.12);
        const scaleX = (rect.width - padX * 2) / bounds.width;
        const scaleY = (rect.height - padY * 2) / bounds.height;
        const clamped = Math.min(1.0, Math.max(MIN_ZOOM, Math.min(scaleX, scaleY)));
        this.state.zoom = Number(clamped.toFixed(2));
        this.state.panX = Math.round(
            (rect.width - bounds.width * this.state.zoom) / 2 - bounds.minX * this.state.zoom
        );
        this.state.panY = Math.round(
            (rect.height - bounds.height * this.state.zoom) / 2 - bounds.minY * this.state.zoom
        );
    }

    zoomBy(delta) {
        const el = this.canvasRef();
        const oldZoom = this.state.zoom;
        const next = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Number((oldZoom + delta).toFixed(2))));
        if (el && next !== oldZoom) {
            const rect = el.getBoundingClientRect();
            const cx = rect.width / 2;
            const cy = rect.height / 2;
            const ratio = next / oldZoom;
            this.state.panX = Math.round(cx - (cx - this.state.panX) * ratio);
            this.state.panY = Math.round(cy - (cy - this.state.panY) * ratio);
        }
        this.state.zoom = next;
    }

    resetZoom() {
        this.zoomBy(1.0 - this.state.zoom);
    }

    onWheel(ev) {
        ev.preventDefault();
        this.zoomBy(ev.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP);
    }

    onCanvasPointerDown(ev) {
        if (
            ev.target.closest(".o_mkauto_trace_actions") ||
            ev.target.closest(".o_mkauto_canvas_controls")
        ) {
            return;
        }
        this._pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (this._pointers.size === 2) {
            const pts = [...this._pointers.values()];
            this._pinchDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
            return;
        }
        this.state.isPanning = true;
        const startX = ev.clientX;
        const startY = ev.clientY;
        const origPanX = this.state.panX;
        const origPanY = this.state.panY;

        const onMove = (mev) => {
            if (this._pointers.has(mev.pointerId)) {
                this._pointers.set(mev.pointerId, { x: mev.clientX, y: mev.clientY });
            }
            if (this._pointers.size === 2) {
                const pts = [...this._pointers.values()];
                const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
                if (this._pinchDist > 0) {
                    this.zoomBy((dist - this._pinchDist) * 0.004);
                }
                this._pinchDist = dist;
                return;
            }
            this.state.panX = origPanX + (mev.clientX - startX);
            this.state.panY = origPanY + (mev.clientY - startY);
        };
        const onUp = (uev) => {
            this._pointers.delete(uev.pointerId);
            if (this._pointers.size < 2) {
                this._pinchDist = 0;
            }
            this.state.isPanning = false;
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    async onOpenTrace(node, ev) {
        if (!node.traceId || ev.target.closest(".o_mkauto_trace_actions")) {
            return;
        }
        ev.stopPropagation();
        await this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Marketing Trace"),
                res_model: "marketing.trace",
                res_id: node.traceId,
                view_mode: "form",
                views: [[false, "form"]],
                target: "new",
            },
            {
                onClose: async () => {
                    await this.props.record.load();
                    await this.reloadPayload();
                },
            }
        );
    }

    async onRunTrace(traceId, ev) {
        ev.stopPropagation();
        if (!traceId || this.state.busyTraceId) {
            return;
        }
        this.state.busyTraceId = traceId;
        try {
            await this.orm.call("marketing.trace", "action_execute", [[traceId]]);
            await this.props.record.load();
            await this.reloadPayload();
        } catch (err) {
            this.notification.add(err?.data?.message || err?.message || _t("Execution failed."), {
                type: "danger",
            });
        } finally {
            this.state.busyTraceId = null;
        }
    }

    async onCancelTrace(traceId, ev) {
        ev.stopPropagation();
        if (!traceId || this.state.busyTraceId) {
            return;
        }
        this.state.busyTraceId = traceId;
        try {
            await this.orm.call("marketing.trace", "action_set_canceled_manual", [[traceId]]);
            await this.props.record.load();
            await this.reloadPayload();
        } finally {
            this.state.busyTraceId = null;
        }
    }
}

registry.category("view_widgets").add("campaign_trace_flow_view", {
    component: CampaignTraceFlowView,
});
