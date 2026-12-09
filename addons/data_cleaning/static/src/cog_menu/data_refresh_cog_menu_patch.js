// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import {
    DataRefreshCogMenu,
    DataRefreshCogMenuItem,
} from "@data_recycle/cog_menu/data_refresh_cog_menu";
import { patch } from "@web/core/utils/patch";

const REFRESH_TARGETS = {
    "data_cleaning.record": {
        resModel: "data_cleaning.model",
        method: "refresh_clean_records",
        domainField: "cleaning_model_id",
    },
    "data_merge.record": {
        resModel: "data_merge.model",
        method: "refresh_duplicates_records",
        domainField: "model_id",
    },
};

patch(DataRefreshCogMenu.prototype, {
    async refreshData() {
        const activeModel = this.env.searchModel?.resModel;
        const spec = REFRESH_TARGETS[activeModel];
        if (!spec) {
            return super.refreshData();
        }
        const selectedRuleId = this._getDomainValue(spec.domainField);
        return this.action.doActionButton({
            type: "object",
            resModel: spec.resModel,
            name: spec.method,
            context: { [spec.domainField]: selectedRuleId },
        });
    },
});

const previousIsDisplayed = DataRefreshCogMenuItem.isDisplayed;
DataRefreshCogMenuItem.isDisplayed = (env) => {
    const model = env.searchModel?.resModel;
    return model in REFRESH_TARGETS || Boolean(previousIsDisplayed(env));
};
