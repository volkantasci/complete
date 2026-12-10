// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { CompleteShopFloorAction } from "@mrp_workorder/js/shop_floor_action";
import { patch } from "@web/core/utils/patch";

const WORKSHEET_STEP_TYPE = "worksheet";
const WORKSHEET_ICON = { cls: "oi oi-filled", icon: "article" };
const WORKSHEET_UNDO_ICON = { cls: "oi", icon: "undo" };

const shopFloorWorksheetPatch = {
    get passFailTypes() {
        const inherited = super.passFailTypes;
        return inherited.includes(WORKSHEET_STEP_TYPE)
            ? inherited
            : [...inherited, WORKSHEET_STEP_TYPE];
    },

    getStepCustomIcon(step) {
        if (step && step.test_type === WORKSHEET_STEP_TYPE) {
            return step.quality_state === "none" ? WORKSHEET_ICON : WORKSHEET_UNDO_ICON;
        }
        return super.getStepCustomIcon(step);
    },

    async onCustomStepAction(wo, step) {
        if (step && step.id && step.test_type === WORKSHEET_STEP_TYPE) {
            if (step.quality_state !== "none") {
                await this.onStepUndo(step);
                return true;
            }
            try {
                const act = await this.orm.call(
                    "quality.check",
                    "action_open_quality_check_wizard",
                    [[step.id]]
                );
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
};

patch(CompleteShopFloorAction.prototype, shopFloorWorksheetPatch);
