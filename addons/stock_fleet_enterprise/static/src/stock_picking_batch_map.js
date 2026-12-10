// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { CompleteMapModel } from "@web_map/map_model";

const dispatchMapModelPatch = {
    get showRoutingNotice() {
        if (this._lastSearch?.context?.hide_routing_notice) {
            return false;
        }
        return super.showRoutingNotice;
    },
};

patch(CompleteMapModel.prototype, dispatchMapModelPatch);
