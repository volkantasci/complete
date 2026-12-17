// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { completeMapView } from "@web_map/map_view";
import { CompleteMapController } from "@web_map/map_controller";
import { CompleteMapModel, formatMapFieldValue } from "@web_map/map_model";
import { CompleteMapRenderer } from "@web_map/map_renderer";

export class StockMapModel extends CompleteMapModel {
    _buildSpecification(groupBySpec) {
        const spec = super._buildSpecification(groupBySpec);
        if (this.fields && this.fields.warehouse_address_id) {
            spec.warehouse_address_id = { fields: { display_name: {} } };
        }
        return spec;
    }
}

export class StockMapRenderer extends CompleteMapRenderer {
    static template = "stock_enterprise.StockMapRenderer";

    get markerPopupRecords() {
        const pin = this.selectedPinObj;
        return pin ? pin.records || [] : [];
    }

    markerReference(rec) {
        const raw = rec.raw || {};
        return raw.name || rec.displayName || "";
    }

    markerScheduledDate(rec) {
        const raw = rec.raw || {};
        const fieldDef = this.props.fields && this.props.fields.scheduled_date;
        return formatMapFieldValue(raw.scheduled_date, fieldDef) || "";
    }

    markerNavigateUrl(rec) {
        return this.props.model.buildSingleNavigateUrl(rec.address, rec.lat, rec.lng);
    }

    onMarkerOpenRecord(ev, rec) {
        const newTab = ev.button === 1 || ev.ctrlKey || ev.metaKey;
        this.props.onOpenRecord(rec.id, newTab);
    }

    onMarkerOpenAux(ev, rec) {
        if (ev.button === 1) {
            ev.preventDefault();
            this.onMarkerOpenRecord(ev, rec);
        }
    }
}

export class StockMapController extends CompleteMapController {
    static Model = StockMapModel;
    static Renderer = StockMapRenderer;
}

export const stockMapView = {
    ...completeMapView,
    Controller: StockMapController,
};

registry.category("views").add("stock_map", stockMapView);
