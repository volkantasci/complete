// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { BomOverviewComponent as BaseOverview } from "@mrp/components/bom_overview/mrp_bom_overview";
import { BomOverviewLine as BaseLine } from "@mrp/components/bom_overview_line/mrp_bom_overview_line";
import { BomOverviewSpecialLine as BaseSpecialLine } from "@mrp/components/bom_overview_special_line/mrp_bom_overview_special_line";
import { BomOverviewTable as BaseTable } from "@mrp/components/bom_overview_table/mrp_bom_overview_table";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

function toBooleanFlag(value) {
    if (Array.isArray(value)) {
        return value.length > 0;
    }
    return Boolean(value);
}

function hasVisibleEcoColumns(component) {
    return toBooleanFlag(component.props.showOptions?.ecos) && !component.forecastMode;
}

function buildOpenEcosWindowAction(productTemplateId) {
    return {
        type: "ir.actions.act_window",
        target: "current",
        name: _t("Engineering Change Orders"),
        res_model: "mrp.eco",
        view_mode: "kanban,list,form",
        views: [
            [false, "kanban"],
            [false, "list"],
            [false, "form"],
        ],
        domain: [
            ["product_tmpl_id", "=", productTemplateId],
            ["state", "!=", "done"],
        ],
        context: { default_product_tmpl_id: productTemplateId },
    };
}

const overviewPlmPatch = {
    setup() {
        super.setup(...arguments);
        this.state.showOptions.ecos = false;
    },
    async getBomData() {
        const payload = await super.getBomData(...arguments);
        // Normalise the server flag (boolean, count or list) to a real boolean before
        // showing the BoM Version and ECOs columns.
        this.state.showOptions.ecos = Boolean(payload && toBooleanFlag(payload.has_ecos));
        return payload;
    },
};

const ecoVisibilityGetterPatch = {
    get showEcos() {
        return hasVisibleEcoColumns(this);
    },
};

const linePlmPatch = {
    get showEcos() {
        return hasVisibleEcoColumns(this);
    },
    async goToEcos() {
        const templateId = this.data?.product_template_id;
        return templateId ? this.actionService.doAction(buildOpenEcosWindowAction(templateId)) : undefined;
    },
};

patch(BaseOverview.prototype, overviewPlmPatch);
patch(BaseTable.prototype, ecoVisibilityGetterPatch);
patch(BaseSpecialLine.prototype, ecoVisibilityGetterPatch);
patch(BaseLine.prototype, linePlmPatch);
