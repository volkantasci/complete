// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { ProductCatalogKanbanController } from "@product/product_catalog/kanban_controller";
import { ProductCatalogKanbanModel } from "@product/product_catalog/kanban_model";
import { ProductCatalogKanbanRenderer } from "@product/product_catalog/kanban_renderer";
import { ProductCatalogKanbanRecord } from "@product/product_catalog/kanban_record";
import { ProductCatalogSearchPanel } from "@product/product_catalog/product_catalog_search_panel";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { rpc } from "@web/core/network/rpc";

export class FSMProductCatalogKanbanController extends ProductCatalogKanbanController {  // fsm catalog
    setup() {
        super.setup();
        this.isFSM = this.props.context.product_catalog_order_model === "planning.slot";
        this.orderId = this.orderId || this.props.context.product_catalog_order_id;
    }

    get isFSMOrder() {
        return this.isFSM;
    }

    _defineButtonContent() {
        if (this.isFSM) {
            this.buttonString = _t("Back to Shift");  // fsm label
            return;
        }
        super._defineButtonContent();
    }

    async backToQuotation() {
        if (this.isFSM && this.env.config.breadcrumbs.length > 1) {
            await this.actionService.restore();
            return;
        }
        return super.backToQuotation();
    }

    async onAddProductFromCatalog(productId, quantity) {
        const res = await rpc("/product/catalog/update_order_line_info", {
            res_model: "planning.slot",
            order_id: this.orderId,
            product_id: productId,
            quantity: quantity,
            intervention_id: this.orderId,
            child_field: "material_line_ids",
        });
        return res;
    }
}

export class FSMProductCatalogKanbanModel extends ProductCatalogKanbanModel {  // fsm model
    _getOrderLinesInfoParams(params, productIds) {
        const res = super._getOrderLinesInfoParams(params, productIds);
        if (params.context.product_catalog_order_model === "planning.slot") {
            res.intervention_id = params.context.product_catalog_order_id;
            res.child_field = "material_line_ids";
        }
        return res;
    }
}

export class FSMProductCatalogKanbanRenderer extends ProductCatalogKanbanRenderer {}
export class FSMProductCatalogKanbanRecord extends ProductCatalogKanbanRecord {  // fsm record
    _getUpdateQuantityAndGetPriceParams() {
        const res = super._getUpdateQuantityAndGetPriceParams();
        if (this.env.orderResModel === "planning.slot") {
            res.intervention_id = this.env.orderId;
            res.child_field = "material_line_ids";
        }
        return res;
    }
}

export const fsmProductCatalogKanbanView = {  // view registration
    ...kanbanView,
    Controller: FSMProductCatalogKanbanController, // controller
    Model: FSMProductCatalogKanbanModel, // model
    Renderer: FSMProductCatalogKanbanRenderer,  // fsm renderer
    Record: FSMProductCatalogKanbanRecord,
    SearchPanel: ProductCatalogSearchPanel,
    buttonTemplate: "FSMProductCatalogKanbanController.Buttons",
};

registry.category("views").add("field_service_product_kanban", fsmProductCatalogKanbanView);  // fsm catalog view
