// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSubEnv } from "@web/owl2/utils";
import { ProductCatalogKanbanController } from "@product/product_catalog/kanban_controller";
import { ProductCatalogKanbanModel } from "@product/product_catalog/kanban_model";
import { ProductCatalogKanbanRenderer } from "@product/product_catalog/kanban_renderer";
import { ProductCatalogKanbanRecord } from "@product/product_catalog/kanban_record";
import { ProductCatalogSearchPanel } from "@product/product_catalog/product_catalog_search_panel";
import { kanbanView } from "@web/views/kanban/kanban_view";

function formatAmount(amount, symbol, position) {
    const formatted = Number(amount || 0).toFixed(2);
    return position === "after" ? `${formatted} ${symbol}` : `${symbol} ${formatted}`;
}

export class FSMCatalogOrderSummary extends Component {
    static template = "FSMProductCatalog.OrderSummary";
    props = useProps({
        summary: t.object(),
        onAddSection: t.function(),
    });

    setup() {
        this.ui = useService("ui");
        this.state = proxy({
            collapsed: false,
            mobileOpen: false,
        });
    }

    get isSmall() {
        return Boolean(this.ui.isSmall);
    }

    get totalFormatted() {
        const s = this.props.summary || {};
        return formatAmount(s.amount_total, s.currency_symbol || "$", s.currency_position || "before");
    }

    formatLineTotal(subtotal) {
        const s = this.props.summary || {};
        return formatAmount(subtotal, s.currency_symbol || "$", s.currency_position || "before");
    }

    toggleCollapse() {
        this.state.collapsed = !this.state.collapsed;
    }

    toggleMobile() {
        this.state.mobileOpen = !this.state.mobileOpen;
    }
}

export class FSMProductCatalogKanbanController extends ProductCatalogKanbanController {  // fsm catalog
    static template = "FSMProductCatalogKanbanView";
    static components = {
        ...ProductCatalogKanbanController.components,
        FSMCatalogOrderSummary,
    };

    setup() {
        super.setup();
        this.isFSM = this.props.context.product_catalog_order_model === "planning.slot";
        this.orderId = this.orderId || this.props.context.product_catalog_order_id;
        this.orderSummary = proxy({
            order_name: "",
            currency_symbol: "$",
            currency_position: "before",
            amount_total: 0.0,
            lines: [],
        });
        useSubEnv({
            onFsmCatalogOrderUpdated: () => this.refreshOrderSummary(),
        });
        onWillStart(async () => {
            if (this.isFSM && this.orderId) {
                await this.refreshOrderSummary();
            }
        });
    }

    get isFSMOrder() {
        return this.isFSM;
    }

    async refreshOrderSummary() {
        if (!this.isFSM || !this.orderId) {
            return;
        }
        const data = await rpc("/product/catalog/fsm_order_summary", {
            order_id: this.orderId,
            intervention_id: this.orderId,
        }).catch(() => null);
        if (data) {
            this.orderSummary.order_name = data.order_name || "";
            this.orderSummary.currency_symbol = data.currency_symbol || "$";
            this.orderSummary.currency_position = data.currency_position || "before";
            this.orderSummary.amount_total = data.amount_total || 0.0;
            this.orderSummary.lines = data.lines || [];
        }
    }

    async onAddSection() {
        if (!this.isFSM || !this.orderId) {
            return;
        }
        const data = await rpc("/product/catalog/fsm_add_section", {
            order_id: this.orderId,
            intervention_id: this.orderId,
            name: _t("Materials"),
        }).catch(() => null);
        if (data && data.order_name !== undefined) {
            this.orderSummary.order_name = data.order_name;
            this.orderSummary.amount_total = data.amount_total || 0.0;
            this.orderSummary.lines = data.lines || [];
        }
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
        await this.refreshOrderSummary();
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

export class FSMProductCatalogKanbanRecord extends ProductCatalogKanbanRecord {  // fsm record
    setup() {
        super.setup();
        this.actionService = useService("action");
    }

    _getUpdateQuantityAndGetPriceParams() {
        const res = super._getUpdateQuantityAndGetPriceParams();
        if (this.env.orderResModel === "planning.slot") {
            res.intervention_id = this.env.orderId;
            res.child_field = "material_line_ids";
        }
        return res;
    }

    updateQuantity(quantity) {
        if (this.productCatalogData.readOnly) {
            return;
        }
        const tracking = this.productCatalogData.tracking;
        if ((tracking === "serial" || tracking === "lot") && Number(quantity || 0) > 0) {
            this.productCatalogData.quantity = quantity;
            this._onQuantityChange();
            return;
        }
        super.updateQuantity(quantity);
    }

    async _onQuantityChange() {
        const result = await this._updateQuantityAndGetPrice();
        this._updateProductCatalogData(result);
        if (result && result.wizard && result.wizard.type === "ir.actions.act_window") {
            await this.actionService.doAction(result.wizard, {
                onClose: async () => {
                    await this.props.record.model.load();
                    this.env.onFsmCatalogOrderUpdated?.();
                },
            });
            return;
        }
        this.env.onFsmCatalogOrderUpdated?.();
    }
}

export class FSMProductCatalogKanbanRenderer extends ProductCatalogKanbanRenderer {
    static components = {
        ...ProductCatalogKanbanRenderer.components,
        KanbanRecord: FSMProductCatalogKanbanRecord,
    };
}

export const fsmProductCatalogKanbanView = {  // view registration
    ...kanbanView,
    Controller: FSMProductCatalogKanbanController,
    Model: FSMProductCatalogKanbanModel,
    Renderer: FSMProductCatalogKanbanRenderer,
    Record: FSMProductCatalogKanbanRecord,
    SearchPanel: ProductCatalogSearchPanel,
    buttonTemplate: "FSMProductCatalogKanbanController.Buttons",
};

registry.category("views").add("field_service_product_kanban", fsmProductCatalogKanbanView);
