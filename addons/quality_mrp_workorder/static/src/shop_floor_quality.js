// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { CompleteShopFloorAction } from "@mrp_workorder/js/shop_floor_action";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";

const SF_ACTION_URL = "/mrp_workorder/shop_floor/action";
const QA_PASS_FAIL_TYPES = new Set(["passfail", "measure"]);
const STEP_ICON_MAP = {
    measure: { cls: "oi", icon: "arrow_range" },
    spreadsheet: { cls: "oi", icon: "grid_view" },
};
const UNDO_ICON = { cls: "oi", icon: "undo" };

const shopFloorQualityPatch = {
    get passFailTypes() {
        return [...QA_PASS_FAIL_TYPES];
    },

    showMoQualityCheckButton(mo) {
        return Boolean(mo && mo.quality_check_todo);
    },

    async onMoQualityChecks(mo) {
        if (!mo || !mo.id) {
            return;
        }
        try {
            const act = await this.orm.call("mrp.production", "check_quality", [[mo.id]]);
            if (act && typeof act === "object") {
                await this.action.doAction(act, { onClose: () => this.refreshState() });
            } else {
                await this.refreshState();
            }
        } catch (err) {
            this._notifyError(err);
        }
    },

    getWoWarningOptionTiles(wo) {
        const tiles = [...super.getWoWarningOptionTiles(wo)];
        tiles.push({
            key: "quality_alert",
            order: 10,
            icon: "warning",
            label: _t("Create a Quality Alert"),
            onClick: () => this.onOptCreateQualityAlert(wo),
        });
        tiles.sort((a, b) => (a.order || 50) - (b.order || 50));
        return tiles;
    },

    async onOptCreateQualityAlert(wo) {
        if (!wo || !wo.id) {
            return;
        }
        this.closeModal();
        try {
            const act = await this.orm.call("mrp.workorder", "button_quality_alert", [[wo.id]]);
            if (act && typeof act === "object") {
                await this.action.doAction(act, { onClose: () => this.refreshState() });
            }
        } catch (err) {
            this._notifyError(err);
        }
    },

    isDualPassFailStep(step) {
        return Boolean(step && step.test_type === "passfail");
    },

    getStepCustomIcon(step) {
        if (!step) {
            return super.getStepCustomIcon(step);
        }
        const mapped = STEP_ICON_MAP[step.test_type];
        if (!mapped) {
            return super.getStepCustomIcon(step);
        }
        return step.quality_state === "none" ? mapped : UNDO_ICON;
    },

    getStepResultLabel(step) {
        if (!step || step.quality_state === "none") {
            return super.getStepResultLabel(step);
        }
        if (this.passFailTypes.includes(step.test_type)) {
            return step.result || (step.quality_state === "pass" ? _t("passed") : _t("failed"));
        }
        return super.getStepResultLabel(step);
    },

    async onStepPassFail(_wo, step, outcome) {
        if (!step || !step.id) {
            return;
        }
        const actionName = outcome === "fail" ? "step_fail" : "step_pass";
        try {
            const resp = await rpc(SF_ACTION_URL, {
                action_name: actionName,
                payload: { check_id: step.id },
            });
            if (resp && resp.action && typeof resp.action === "object") {
                await this.action.doAction(resp.action, { onClose: () => this.refreshState() });
            } else {
                await this.refreshState();
            }
        } catch (err) {
            this._notifyError(err);
        }
    },

    async onCustomStepAction(wo, step) {
        if (!step || !step.id) {
            return super.onCustomStepAction(wo, step);
        }
        if (step.test_type === "measure") {
            if (step.quality_state !== "none") {
                await this.onStepUndo(step);
                return true;
            }
            const currentVal = Number.isFinite(Number(step.measure))
                ? Number(step.measure).toFixed(2)
                : "0.00";
            this.state.measureModal = {
                workorderId: wo.id,
                checkId: step.id,
                title: step.title || _t("Measure"),
                value: currentVal,
                normUnit: step.norm_unit || "",
            };
            this.state.modal = "measure";
            return true;
        }
        if (step.test_type === "spreadsheet") {
            if (step.quality_state !== "none") {
                await this.onStepUndo(step);
                return true;
            }
            try {
                const act = await this.orm.call("quality.check", "action_open_spreadsheet", [
                    [step.id],
                ]);
                if (act && typeof act === "object") {
                    await this.action.doAction(act, { onClose: () => this.refreshState() });
                }
            } catch (err) {
                this._notifyError(err);
            }
            return true;
        }
        return super.onCustomStepAction(wo, step);
    },

    async saveMeasureModal() {
        const draft = this.state.measureModal;
        if (!draft || !draft.checkId) {
            this.closeModal();
            return;
        }
        const parsed = Number.parseFloat(String(draft.value).replace(",", "."));
        if (Number.isNaN(parsed)) {
            this.notification.add(_t("Enter a valid numeric measurement."), { type: "warning" });
            return;
        }
        try {
            const resp = await rpc(SF_ACTION_URL, {
                action_name: "step_measure",
                payload: { check_id: draft.checkId, measure: parsed },
            });
            this.closeModal();
            if (resp && resp.action && typeof resp.action === "object") {
                await this.action.doAction(resp.action, { onClose: () => this.refreshState() });
            } else {
                await this.refreshState();
            }
        } catch (err) {
            this._notifyError(err);
        }
    },

    onMeasureKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.saveMeasureModal();
        }
    },

    async onCustomCommandBarcode(cmd, activeWo) {
        if (cmd === "PASS" || cmd === "FAIL") {
            const target =
                (activeWo.steps || []).find((s) => s.is_current && s.quality_state === "none") ||
                (activeWo.steps || []).find((s) => s.quality_state === "none");
            if (target) {
                await this.onStepPassFail(activeWo, target, cmd === "FAIL" ? "fail" : "pass");
                return;
            }
        }
        return super.onCustomCommandBarcode(cmd, activeWo);
    },
};

patch(CompleteShopFloorAction.prototype, shopFloorQualityPatch);
