// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";

function buildBarcodeCallOptions() {
    const ctx = {};
    ctx.barcode_view = true;
    return { context: ctx };
}

const QUALITY_ENDPOINTS = Object.freeze({
    batchPending: "action_open_quality_check_wizard",
    manualCheck: "action_open_on_demand_quality_check",
    singlePending: "check_quality",
});

const TERMINAL_CHECK_STATES = new Set(["pass", "fail"]);

const MESSAGES = Object.freeze({
    allCompleted: "Every quality check has already been completed.",
    manualFailed: "Unable to start an on-demand check.",
    pendingFailed: "Unable to open quality checks.",
});

function hasPendingChecks(controller) {
    const header = controller.state && controller.state.picking;
    return Boolean(header && header.quality_check_todo);
}

function isInteractiveOperation(controller) {
    return Boolean(!controller.isInventory && !controller.isClosedTransfer);
}

function canStartManualInspection(controller) {
    const groups = controller.state && controller.state.groups;
    return Boolean(
        isInteractiveOperation(controller) &&
            !controller.isBatch &&
            controller.resId &&
            groups &&
            groups.group_user_regular
    );
}

function extractRpcErrorMessage(error, fallbackText) {
    const serverPayload = error && error.data;
    return (serverPayload && serverPayload.message) || fallbackText;
}

async function refreshEvaluatedLines(controller) {
    await controller.reloadData();
    const currentLines = (controller.state && controller.state.lines) || [];
    for (const entry of currentLines) {
        if (TERMINAL_CHECK_STATES.has(entry.check_state)) {
            entry.demand = entry.qty_done;
        }
    }
}

function normalizeWindowAction(payload) {
    if (payload.type !== "ir.actions.act_window" || Array.isArray(payload.views)) {
        return payload;
    }
    const modeTokens = String(payload.view_mode || "form")
        .split(",")
        .map((entry) => entry.trim())
        .filter(Boolean);
    const firstId = Array.isArray(payload.view_id)
        ? payload.view_id[0]
        : payload.view_id || false;
    const viewPairs = modeTokens.map((mode, index) => [index === 0 ? firstId : false, mode]);
    return { ...payload, views: viewPairs.length ? viewPairs : [[false, "form"]] };
}

async function openInspectionAction(controller, rpcEndpoint, fallbackError, emptyInfo) {
    try {
        const result = await controller.orm.call(
            controller.modelName,
            rpcEndpoint,
            [[controller.resId]],
            buildBarcodeCallOptions()
        );
        if (result && typeof result === "object") {
            await controller.action.doAction(normalizeWindowAction(result), {
                onClose: () => refreshEvaluatedLines(controller),
            });
            return;
        }
        if (emptyInfo) {
            controller.notification.add(emptyInfo, { type: "info" });
            await refreshEvaluatedLines(controller);
        }
    } catch (error) {
        controller.notifyError(extractRpcErrorMessage(error, fallbackError));
    }
}

patch(StockBarcodeClientAction.prototype, {
    get displayQualityChecksButton() {
        return Boolean(
            isInteractiveOperation(this) && !this.isInByProductsMode && hasPendingChecks(this)
        );
    },

    get highlightValidateButton() { return hasPendingChecks(this) ? false : super.highlightValidateButton; },

    get displayOnDemandQualityButton() {
        return canStartManualInspection(this);
    },

    get qualityCheckRpcMethod() {
        return this.isBatch ? QUALITY_ENDPOINTS.batchPending : QUALITY_ENDPOINTS.singlePending;
    },

    async syncLinesAfterQualityCheck() {
        await refreshEvaluatedLines(this);
    },

    async onActionWizardClosed() {
        await refreshEvaluatedLines(this);
    },

    checkQuality: async function runPendingQualityChecks() {
        if (!this.resId) {
            return;
        }
        await openInspectionAction(
            this,
            this.qualityCheckRpcMethod,
            MESSAGES.pendingFailed,
            MESSAGES.allCompleted
        );
    },

    onDemandQualityCheck: async function runManualQualityCheck() {
        if (!this.resId || this.isBatch) {
            return;
        }
        await openInspectionAction(
            this,
            QUALITY_ENDPOINTS.manualCheck,
            MESSAGES.manualFailed,
            null
        );
    },
});
