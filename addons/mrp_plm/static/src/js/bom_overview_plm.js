// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { BomOverviewComponent } from "@mrp/components/bom_overview/mrp_bom_overview";
import { BomOverviewTable } from "@mrp/components/bom_overview_table/mrp_bom_overview_table";
import { BomOverviewLine } from "@mrp/components/bom_overview_line/mrp_bom_overview_line";
import { BomOverviewSpecialLine } from "@mrp/components/bom_overview_special_line/mrp_bom_overview_special_line";

patch(BomOverviewComponent.prototype, {
    setup() {
        super.setup();
        this.state.showOptions.ecos = false;
    },

    async getBomData() {
        const bomData = await super.getBomData();
        this.state.showOptions.ecos = Boolean(bomData?.has_ecos);
        return bomData;
    },
});

patch(BomOverviewTable.prototype, {
    get showEcos() {
        return Boolean(this.props.showOptions.ecos && !this.forecastMode);
    },
});

patch(BomOverviewLine.prototype, {
    get showEcos() {
        return Boolean(this.props.showOptions.ecos && !this.forecastMode);
    },

    async goToEcos() {
        const tmplId = this.data.product_template_id;
        if (!tmplId) {
            return;
        }
        return this.actionService.doAction({
            name: _t("Engineering Change Orders"),
            type: "ir.actions.act_window",
            res_model: "mrp.eco",
            domain: [
                ["product_tmpl_id", "=", tmplId],
                ["state", "!=", "done"],
            ],
            views: [
                [false, "kanban"],
                [false, "list"],
                [false, "form"],
            ],
            view_mode: "kanban,list,form",
            target: "current",
            context: {
                default_product_tmpl_id: tmplId,
            },
        });
    },
});

patch(BomOverviewSpecialLine.prototype, {
    get showEcos() {
        return Boolean(this.props.showOptions.ecos && !this.forecastMode);
    },
});
