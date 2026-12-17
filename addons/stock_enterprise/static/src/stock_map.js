// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";  // stock-ent
import { completeMapView } from "@web_map/map_view";  // stock-ent
import { CompleteMapController } from "@web_map/map_controller";  // stock-ent
import { CompleteMapModel, formatMapFieldValue } from "@web_map/map_model";  // stock-ent
import { CompleteMapRenderer } from "@web_map/map_renderer";  // stock-ent

export class StockMapModel extends CompleteMapModel {  // stock-ent
    _buildSpecification(groupBySpec) {  // stock-ent
        const spec = super._buildSpecification(groupBySpec);  // stock-ent
        if (this.fields && this.fields.warehouse_address_id) {  // stock-ent
            spec.warehouse_address_id = { fields: { display_name: {} } };  // stock-ent
        }
        return spec;
    }
}

export class StockMapRenderer extends CompleteMapRenderer {  // stock-ent
    static template = "stock_enterprise.StockMapRenderer";  // stock-ent

    get markerPopupRecords() {  // stock-ent
        const pin = this.selectedPinObj;  // stock-ent
        return pin ? pin.records || [] : [];  // stock-ent
    }

    markerReference(rec) {
        const raw = rec.raw || {};  // stock-ent
        return raw.name || rec.displayName || "";  // stock-ent
    }

    markerScheduledDate(rec) {  // stock-ent
        const raw = rec.raw || {};  // stock-ent
        const fieldDef = this.props.fields && this.props.fields.scheduled_date;  // stock-ent
        return formatMapFieldValue(raw.scheduled_date, fieldDef) || "";  // stock-ent
    }

    markerNavigateUrl(rec) {
        return this.props.model.buildSingleNavigateUrl(rec.address, rec.lat, rec.lng);  // stock-ent
    }

    onMarkerOpenRecord(ev, rec) {  // stock-ent
        const newTab = ev.button === 1 || ev.ctrlKey || ev.metaKey;  // stock-ent
        this.props.onOpenRecord(rec.id, newTab);  // stock-ent
    }

    onMarkerOpenAux(ev, rec) {  // stock-ent
        if (ev.button === 1) {
            ev.preventDefault();
            this.onMarkerOpenRecord(ev, rec);  // stock-ent
        }
    }
}

export class StockMapController extends CompleteMapController {  // stock-ent
    static Model = StockMapModel;  // stock-ent
    static Renderer = StockMapRenderer;  // stock-ent
}

export const stockMapView = {  // stock-ent
    ...completeMapView,
    Controller: StockMapController,  // stock-ent
};

registry.category("views").add("stock_map", stockMapView);  // stock-ent
