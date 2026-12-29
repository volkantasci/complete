// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import {
    Component,
    onMounted,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
    t,
    useEffect,
    useProps,
    useSubEnv,
} from "@odoo/owl";
import "@mail/core/web/action_dialog_patch";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ActionDialog } from "@web/webclient/actions/action_dialog";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import {
    buildM2OFieldDescription,
    Many2OneField,
    many2OneFieldProps,
} from "@web/views/fields/many2one/many2one_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

import { AddStepMenu } from "./add_step_popover";
import { CampaignTemplateDialog } from "./campaign_template_dialog";
import { buildFlowGraph, computeGraphBounds, X_STEP } from "./flow_layout";

// The campaign flow opens its step dialogs with the expand-to-full-screen flag disabled.
patch(ActionDialog.prototype, {
    get canExpand() {
        const actionProps = this.actionProps.actionProps || {};
        if (actionProps.context?.canExpand === false) {
            return false;
        }
        return super.canExpand;
    },
});

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 4.0;
const ZOOM_STEP = 0.1;

// ---------------------------------------------------------------------------
// 1. Autosize Char Field (autosize_char)
// ---------------------------------------------------------------------------

export class AutosizeCharField extends Component {
    static template = "marketing_automation.AutosizeCharField";
    props = useProps({
        ...standardFieldProps,
        placeholder: t.string().optional(""),
    });

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    get inputSize() {
        const len = Math.max(this.value.length, (this.props.placeholder || "").length, 16);
        return Math.min(Math.max(len + 1, 16), 36);
    }

    onInput(ev) {
        this.props.record.update({ [this.props.name]: ev.target.value });
    }
}

registry.category("fields").add("autosize_char", {
    component: AutosizeCharField,
    displayName: _t("Auto-size Text"),
    supportedTypes: ["char"],
    extractProps({ attrs, placeholder }) {
        return {
            placeholder: placeholder || attrs.placeholder || "",
        };
    },
});

// ---------------------------------------------------------------------------
// 2. Mailing Many2One with "Start Designing" CTA (mailing_many2one)
// ---------------------------------------------------------------------------

export class MailingMany2OneField extends Many2OneField {
    static template = "marketing_automation.MailingMany2OneField";
    props = useProps({
        ...many2OneFieldProps,
    });

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    get showStartDesigning() {
        const count = Number(this.props.record.data.campaign_mass_mailing_count || 0);
        const current = this.props.record.data[this.props.name];
        return count === 0 && !current && !this.props.readonly;
    }

    async onStartDesigning() {
        const rec = this.props.record;
        if (!rec.resId || rec.dirty) {
            const ok = await rec.save();
            if (!ok) {
                return;
            }
        }
        const action = await this.orm.call(
            "marketing.activity",
            "action_start_designing_mailing",
            [[rec.resId]]
        );
        await this.actionService.doAction({ type: "ir.actions.act_window_close" });
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

registry.category("fields").add("mailing_many2one", {
    ...buildM2OFieldDescription(MailingMany2OneField),
    fieldDependencies: [
        { name: "campaign_mass_mailing_count", type: "integer" },
        { name: "utm_campaign_id", type: "many2one" },
        { name: "model_id", type: "many2one" },
    ],
});

// ---------------------------------------------------------------------------
// 3. Chatter Side Panel Toggle Widget (campaign_panel_buttons)
// ---------------------------------------------------------------------------

export class CampaignPanelButtons extends Component {
    static template = "marketing_automation.CampaignPanelButtons";
    props = useProps({ ...standardWidgetProps });

    get isOpen() {
        return Boolean(this.env.panelState?.isOpen);
    }

    onToggle() {
        if (this.env.panelState) {
            this.env.panelState.isOpen = !this.env.panelState.isOpen;
        }
    }
}

registry.category("view_widgets").add("campaign_panel_buttons", {
    component: CampaignPanelButtons,
});

// ---------------------------------------------------------------------------
// 4. Full-Height Campaign Form Controller (marketing_campaign_form_view)
// ---------------------------------------------------------------------------

export class CampaignFormController extends FormController {
    setup() {
        super.setup();
        this.panelState = proxy({ isOpen: false });
        useSubEnv({ panelState: this.panelState });

        useEffect(
            () => {
                const open = this.panelState.isOpen;
                const el = document.querySelector(".o_mkauto_campaign_form");
                if (el) {
                    el.classList.toggle("o_mkauto_panel_open", open);
                }
            },
            () => [this.panelState.isOpen]
        );
    }

    get className() {
        const base = super.className;
        const extra = this.panelState?.isOpen
            ? "o_mkauto_full_form o_mkauto_panel_open"
            : "o_mkauto_full_form";
        if (typeof base === "string") {
            return `${base} ${extra}`;
        }
        return { ...(base || {}), o_mkauto_full_form: true, o_mkauto_panel_open: Boolean(this.panelState?.isOpen) };
    }
}

registry.category("views").add("marketing_campaign_form_view", {
    ...formView,
    Controller: CampaignFormController,
});

// ---------------------------------------------------------------------------
// 5. Interactive Campaign Flow Canvas Widget (campaign_flow_view)
// ---------------------------------------------------------------------------

export class CampaignFlowView extends Component {
    static template = "marketing_automation.CampaignFlowView";
    static components = { AddStepMenu };
    props = useProps({ ...standardFieldProps });

    canvasRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.dialogService = useService("dialog");
        this.notification = useService("notification");

        this.view = proxy({
            zoom: 1.0,
            panX: 40,
            panY: 40,
            isPanning: false,
            draggingKey: null,
            localOffsets: {},
            pendingForks: [],
            menu: null,
            canCreateServerAction: false,
            modelLabel: "",
        });

        this._nextForkId = 1;
        this._hasAutoFittedForId = null;
        this._resizeObserver = null;
        this._pointers = new Map();
        this._pinchDist = 0;

        onWillStart(async () => {
            try {
                this.view.canCreateServerAction = Boolean(
                    await this.orm.call("marketing.campaign", "can_create_server_action", [])
                );
            } catch {
                this.view.canCreateServerAction = false;
            }
            await this._resolveModelLabel();
        });

        onMounted(() => {
            const el = this.canvasRef();
            if (el) {
                this._resizeObserver = new ResizeObserver(() => {
                    if (!this.isOnboarding) {
                        this.fitToView();
                    }
                });
                this._resizeObserver.observe(el);
                if (!this.isOnboarding) {
                    requestAnimationFrame(() => this.fitToView());
                }
            }
        });

        onWillUnmount(() => {
            if (this._resizeObserver) {
                this._resizeObserver.disconnect();
            }
        });

        useEffect(
            () => {
                const resId = this.props.record.resId;
                const count = this.activityRecords.length;
                const mName = this.props.record.data.model_name;
                this._resolveModelLabel();
                const sig = `${resId || "new"}:${count}`;
                if (resId && sig !== this._hasAutoFittedForId) {
                    this._hasAutoFittedForId = sig;
                    requestAnimationFrame(() => this.fitToView());
                }
                void mName;
            },
            () => [
                this.props.record.resId,
                this.activityRecords.length,
                this.props.record.data.model_name,
            ]
        );
    }

    async _resolveModelLabel() {
        const data = this.props.record.data;
        const modelRef = data.model_id;
        const direct = modelRef?.display_name || (Array.isArray(modelRef) ? modelRef[1] : "");
        if (direct) {
            this.view.modelLabel = direct;
            return;
        }
        const mName = data.model_name;
        if (!mName) {
            this.view.modelLabel = "Contact";
            return;
        }
        const known = {
            "res.partner": "Contact",
            "mailing.contact": "Mailing Contact",
        };
        if (known[mName]) {
            this.view.modelLabel = known[mName];
            return;
        }
        const mid = modelRef?.id || (Array.isArray(modelRef) ? modelRef[0] : modelRef);
        if (mid) {
            try {
                const rows = await this.orm.read("ir.model", [mid], ["name"]);
                if (rows?.[0]?.name) {
                    this.view.modelLabel = rows[0].name;
                    return;
                }
            } catch {
                // Fall back to model technical name
            }
        }
        this.view.modelLabel = mName;
    }

    get isOnboarding() {
        return !this.props.record.resId && this.activityRecords.length === 0;
    }

    get activityRecords() {
        const list = this.props.record.data[this.props.name];
        return list?.records || [];
    }

    get campaignMeta() {
        const data = this.props.record.data;
        const fieldsDef = this.props.record.fields;
        const enrollSel = fieldsDef.enroll_type?.selection || [];
        const enrollLabel =
            enrollSel.find(([k]) => k === data.enroll_type)?.[1] || data.enroll_type || "Filter";
        const modelRef = data.model_id;
        const modelLabel =
            modelRef?.display_name ||
            (Array.isArray(modelRef) ? modelRef[1] : "") ||
            this.view.modelLabel ||
            (data.model_name === "mailing.contact" ? "Mailing Contact" : "Contact");
        const baseCoords = { ...(data.view_coordinates || {}) };
        for (const [k, offset] of Object.entries(this.view.localOffsets)) {
            if (k.startsWith("campaign:")) {
                const ck = k.slice("campaign:".length);
                baseCoords[ck] = offset;
            }
        }
        return {
            id: this.props.record.resId,
            model_label: modelLabel,
            enroll_type: data.enroll_type,
            enroll_type_label: enrollLabel,
            collect_reply_early_end: Boolean(data.collect_reply_early_end),
            view_coordinates: baseCoords,
        };
    }

    get normalizedActivities() {
        return this.activityRecords.map((rec) => {
            const d = rec.data;
            const coords = { ...(d.view_coordinates || {}) };
            for (const [k, pt] of Object.entries(this.view.localOffsets)) {
                const prefix = `act:${rec.resId}:`;
                if (k.startsWith(prefix)) {
                    coords[k.slice(prefix.length)] = pt;
                }
            }
            const getRelId = (val) => (val ? val.id || (Array.isArray(val) ? val[0] : val) : false);
            const getRelName = (val) =>
                val ? val.display_name || (Array.isArray(val) ? val[1] : "") : "";
            return {
                id: rec.resId,
                name: d.name || "",
                description: d.description || "",
                activity_type: d.activity_type,
                server_action_state: d.server_action_state || false,
                parent_id: getRelId(d.parent_id),
                is_split_no: Boolean(d.is_split_no),
                trigger_type: d.trigger_type,
                triggering_activity_id: getRelId(d.triggering_activity_id),
                triggering_activity_name: getRelName(d.triggering_activity_id),
                mass_mailing_subject: getRelName(d.mass_mailing_id),
                interval_number: Number(d.interval_number || 0),
                interval_type: d.interval_type || "hours",
                validity_duration: Boolean(d.validity_duration),
                validity_duration_number: Number(d.validity_duration_number || 0),
                validity_duration_type: d.validity_duration_type || "hours",
                split_domain: d.split_domain || "",
                wait_value_domain: d.wait_value_domain || "",
                total_sent: Number(d.total_sent || 0),
                total_open: Number(d.total_open || 0),
                total_click: Number(d.total_click || 0),
                total_reply: Number(d.total_reply || 0),
                total_bounce: Number(d.total_bounce || 0),
                view_coordinates: coords,
            };
        });
    }

    get graph() {
        return buildFlowGraph({
            campaign: this.campaignMeta,
            activities: this.normalizedActivities,
            pendingForks: this.view.pendingForks,
        });
    }

    get canvasBgStyle() {
        const spacing = Math.max(8, 20 * this.view.zoom);
        return `background-size: ${spacing}px ${spacing}px; background-position: ${this.view.panX}px ${this.view.panY}px;`;
    }

    get stageStyle() {
        return `transform: translate(${this.view.panX}px, ${this.view.panY}px) scale(${this.view.zoom});`;
    }

    get zoomPercent() {
        return `${Math.round(this.view.zoom * 100)}%`;
    }

    // ------------------------------------------------------------------
    // Zoom / Fit / Tidy Up
    // ------------------------------------------------------------------

    fitToView() {
        const el = this.canvasRef();
        if (!el) {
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
        this.view.zoom = Number(clamped.toFixed(2));
        this.view.panX = Math.round(
            (rect.width - bounds.width * this.view.zoom) / 2 - bounds.minX * this.view.zoom
        );
        this.view.panY = Math.round(
            (rect.height - bounds.height * this.view.zoom) / 2 - bounds.minY * this.view.zoom
        );
    }

    zoomBy(delta) {
        const el = this.canvasRef();
        const oldZoom = this.view.zoom;
        const next = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Number((oldZoom + delta).toFixed(2))));
        if (el && next !== oldZoom) {
            const rect = el.getBoundingClientRect();
            const cx = rect.width / 2;
            const cy = rect.height / 2;
            const ratio = next / oldZoom;
            this.view.panX = Math.round(cx - (cx - this.view.panX) * ratio);
            this.view.panY = Math.round(cy - (cy - this.view.panY) * ratio);
        }
        this.view.zoom = next;
    }

    resetZoom() {
        this.zoomBy(1.0 - this.view.zoom);
    }

    onWheel(ev) {
        ev.preventDefault();
        const factor = ev.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP;
        this.zoomBy(factor);
    }

    async onTidyUp() {
        const resId = this.props.record.resId;
        if (!resId) {
            return;
        }
        this.view.localOffsets = {};
        await this.orm.call("marketing.campaign", "action_sort_steps", [[resId]]);
        await this.props.record.load();
        requestAnimationFrame(() => this.fitToView());
    }

    // ------------------------------------------------------------------
    // Canvas Panning & Node Dragging (Mouse + Touch)
    // ------------------------------------------------------------------

    onCanvasPointerDown(ev) {
        if (
            ev.target.closest(".o_mkauto_node") ||
            ev.target.closest(".o_mkauto_end_flag") ||
            ev.target.closest(".o_mkauto_edge_btn") ||
            ev.target.closest(".o_mkauto_canvas_controls") ||
            ev.target.closest(".o_mkauto_add_step_menu")
        ) {
            return;
        }
        this.view.menu = null;
        this._pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (this._pointers.size === 2) {
            const pts = [...this._pointers.values()];
            this._pinchDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
            return;
        }
        this.view.isPanning = true;
        const startX = ev.clientX;
        const startY = ev.clientY;
        const origPanX = this.view.panX;
        const origPanY = this.view.panY;

        const onMove = (mev) => {
            if (this._pointers.has(mev.pointerId)) {
                this._pointers.set(mev.pointerId, { x: mev.clientX, y: mev.clientY });
            }
            if (this._pointers.size === 2) {
                const pts = [...this._pointers.values()];
                const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
                if (this._pinchDist > 0) {
                    const delta = (dist - this._pinchDist) * 0.004;
                    this.zoomBy(delta);
                }
                this._pinchDist = dist;
                return;
            }
            this.view.panX = origPanX + (mev.clientX - startX);
            this.view.panY = origPanY + (mev.clientY - startY);
        };
        const onUp = (uev) => {
            this._pointers.delete(uev.pointerId);
            if (this._pointers.size < 2) {
                this._pinchDist = 0;
            }
            this.view.isPanning = false;
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    onNodePointerDown(item, ev) {
        if (
            ev.button !== 0 ||
            ev.target.closest(".o_mkauto_reply_launcher") ||
            ev.target.closest(".o_mkauto_stat_link")
        ) {
            return;
        }
        ev.stopPropagation();
        const startX = ev.clientX;
        const startY = ev.clientY;
        const origX = item.x;
        const origY = item.y;
        let moved = false;

        const onMove = (mev) => {
            const dx = mev.clientX - startX;
            const dy = mev.clientY - startY;
            if (!moved && Math.hypot(dx, dy) > 5) {
                moved = true;
                this.view.draggingKey = item.key;
            }
            if (moved) {
                const nx = Math.round(origX + dx / this.view.zoom);
                const ny = Math.round(origY + dy / this.view.zoom);
                if (item.coordOwner === "pending_fork") {
                    const fork = this.view.pendingForks.find((f) => f.id === item.pendingForkId);
                    if (fork) {
                        fork.x = nx;
                        fork.y = ny;
                    }
                } else {
                    this.view.localOffsets = {
                        ...this.view.localOffsets,
                        [item.key]: { x: nx, y: ny },
                    };
                }
            }
        };

        const onUp = async () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
            this.view.draggingKey = null;

            if (moved) {
                const finalPt = this.view.localOffsets[item.key];
                if (finalPt && item.coordOwner === "campaign" && this.props.record.resId) {
                    const merged = {
                        ...(this.props.record.data.view_coordinates || {}),
                        [item.coordKey]: finalPt,
                    };
                    await this.orm.write("marketing.campaign", [this.props.record.resId], {
                        view_coordinates: merged,
                    });
                    await this.props.record.load();
                    const copy = { ...this.view.localOffsets };
                    delete copy[item.key];
                    this.view.localOffsets = copy;
                } else if (finalPt && item.coordOwner === "activity" && item.activityId) {
                    const actRec = this.activityRecords.find((r) => r.resId === item.activityId);
                    const merged = {
                        ...(actRec?.data?.view_coordinates || {}),
                        [item.coordKey]: finalPt,
                    };
                    await this.orm.write("marketing.activity", [item.activityId], {
                        view_coordinates: merged,
                    });
                    await this.props.record.load();
                    const copy = { ...this.view.localOffsets };
                    delete copy[item.key];
                    this.view.localOffsets = copy;
                }
            } else {
                await this.onItemClick(item);
            }
        };

        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    // ------------------------------------------------------------------
    // Onboarding, Trigger, Reply Path & Step Modals
    // ------------------------------------------------------------------

    async onDefineTrigger() {
        const rec = this.props.record;
        if (!rec.resId) {
            if (!rec.data.campaign_title) {
                await rec.update({ campaign_title: _t("Untitled Campaign") });
            }
            const saved = await rec.save();
            if (!saved) {
                return;
            }
        }
        const action = await this.orm.call(
            "marketing.campaign",
            "action_open_trigger_modal",
            [[rec.resId]]
        );
        await this.actionService.doAction(action, {
            onClose: async () => {
                await this.props.record.load();
                requestAnimationFrame(() => this.fitToView());
            },
        });
    }

    onLoadTemplate() {
        this.dialogService.add(CampaignTemplateDialog, {
            onTemplateLoaded: async (action) => {
                if (action) {
                    await this.actionService.doAction(action, { clearBreadcrumbs: false });
                }
            },
        });
    }

    async onOpenReplyConfig() {
        const rec = this.props.record;
        if (!rec.resId) {
            return;
        }
        const action = await this.orm.call(
            "marketing.campaign",
            "action_open_reply_modal",
            [[rec.resId]]
        );
        await this.actionService.doAction(action, {
            onClose: async () => {
                await this.props.record.load();
            },
        });
    }

    async onEnableReplyPath(ev) {
        ev.stopPropagation();
        if (!this.props.record.resId) {
            return;
        }
        await this.orm.call("marketing.campaign", "action_enable_reply_path", [
            [this.props.record.resId],
        ]);
        await this.props.record.load();
        requestAnimationFrame(() => this.fitToView());
    }

    async onItemClick(item) {
        if (item.kind === "pending_fork") {
            this.view.pendingForks = this.view.pendingForks.filter(
                (f) => f.id !== item.pendingForkId
            );
            return;
        }
        if (item.kind === "flag") {
            return;
        }
        if (item.kind === "campaign") {
            await this.onDefineTrigger();
            return;
        }
        if (item.kind === "reply_trigger") {
            await this.onOpenReplyConfig();
            return;
        }
        if (item.kind === "activity" && item.activityId) {
            const action = await this.orm.call(
                "marketing.campaign",
                "action_edit_step",
                [[this.props.record.resId], item.activityId, item.slot]
            );
            await this.actionService.doAction(action, {
                onClose: async () => {
                    await this.props.record.load();
                },
            });
        }
    }

    onOpenAddStep(edge, ev) {
        ev.stopPropagation();
        const rect = ev.currentTarget.getBoundingClientRect();
        this.view.menu = {
            left: rect.left,
            top: rect.bottom + 8,
            anchorTop: rect.top,
            anchorBottom: rect.bottom,
            edge,
        };
    }

    closeAddStepMenu() {
        this.view.menu = null;
    }

    async onSelectStepType(stepKey) {
        const menu = this.view.menu;
        if (!menu || !menu.edge?.insertCtx) {
            return;
        }
        const ctx = menu.edge.insertCtx;
        const campId = this.props.record.resId;

        if (stepKey === "new_path") {
            const sourceKey = this._resolveForkSourceKey(ctx);
            const origin = this.graph.nodes.find((n) => n.key === sourceKey);
            const ox = origin ? origin.x + X_STEP : 430;
            const oy = origin ? origin.y + 135 : 380;
            this.view.pendingForks = [
                ...this.view.pendingForks,
                {
                    id: this._nextForkId++,
                    sourceKey,
                    activityId: this._resolveForkActivityId(ctx),
                    afterFakeStepType: ctx.afterFakeStepType || false,
                    isReplyRoot: Boolean(ctx.isReplyRoot),
                    x: ox,
                    y: oy,
                },
            ];
            this.view.menu = null;
            return;
        }

        try {
            let action = null;
            if (ctx.mode === "after") {
                action = await this.orm.call(
                    "marketing.campaign",
                    "add_step_after",
                    [[campId], stepKey, ctx.activityId || false],
                    {
                        is_split_no: Boolean(ctx.isSplitNo),
                        is_reply_root: Boolean(ctx.isReplyRoot),
                    }
                );
            } else if (ctx.mode === "before") {
                action = await this.orm.call(
                    "marketing.campaign",
                    "add_step_before",
                    [[campId], stepKey, ctx.activityId, ctx.afterFakeStepType || false]
                );
            } else if (ctx.mode === "fork") {
                action = await this.orm.call(
                    "marketing.campaign",
                    "add_forking_step",
                    [[campId], stepKey, ctx.activityId || false, ctx.afterFakeStepType || false],
                    { is_reply_root: Boolean(ctx.isReplyRoot) }
                );
                this.view.pendingForks = this.view.pendingForks.filter((f) => f.id !== ctx.forkId);
            }
            this.view.menu = null;
            await this.props.record.load();
            if (action) {
                await this.actionService.doAction(action, {
                    onClose: async () => {
                        await this.props.record.load();
                        requestAnimationFrame(() => this.fitToView());
                    },
                });
            }
        } catch (err) {
            // Keep Add Step menu open and surface a danger notification toast
            const msg =
                err?.data?.message ||
                err?.message ||
                _t("This step type cannot be inserted at the selected position.");
            this.notification.add(msg, { type: "danger" });
        }
    }

    _resolveForkSourceKey(ctx) {
        if (ctx.mode === "after") {
            if (!ctx.activityId) {
                return ctx.isReplyRoot ? "campaign:reply_trigger" : "campaign:trigger";
            }
            return `act:${ctx.activityId}:activity`;
        }
        if (ctx.mode === "before") {
            if (ctx.afterFakeStepType) {
                return `act:${ctx.activityId}:${ctx.afterFakeStepType}`;
            }
            const act = this.normalizedActivities.find((a) => a.id === ctx.activityId);
            if (act?.parent_id) {
                return `act:${act.parent_id}:activity`;
            }
            return act?.trigger_type === "collect_reply"
                ? "campaign:reply_trigger"
                : "campaign:trigger";
        }
        return "campaign:trigger";
    }

    _resolveForkActivityId(ctx) {
        if (ctx.mode === "after") {
            return ctx.activityId || false;
        }
        if (ctx.mode === "before") {
            if (ctx.afterFakeStepType) {
                return ctx.activityId;
            }
            const act = this.normalizedActivities.find((a) => a.id === ctx.activityId);
            return act?.parent_id || false;
        }
        return false;
    }

    async onStatClick(activityId, method, ev) {
        ev.stopPropagation();
        const action = await this.orm.call("marketing.activity", method, [[activityId]]);
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

registry.category("fields").add("campaign_flow_view", {
    component: CampaignFlowView,
    displayName: _t("Campaign Flow"),
    supportedTypes: ["one2many"],
});
