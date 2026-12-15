// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { completeMapView } from "@web_map/map_view";
import { CompleteMapController } from "@web_map/map_controller";
import { CompleteMapModel } from "@web_map/map_model";
import { CompleteMapRenderer } from "@web_map/map_renderer";

const PRIORITY_COLORS = {
    "0": "#6CC1ED",
    "1": "#F7CD1F",
    "2": "#F06050",
    "3": "#D6145F",
};

export class PlanningFieldServiceMapModel extends CompleteMapModel {
    _getRecordColor(record) {
        return PRIORITY_COLORS[record.priority] || PRIORITY_COLORS["0"];
    }
}

export class PlanningFieldServiceMapRenderer extends CompleteMapRenderer {
    get markerColor() {
        return PRIORITY_COLORS;
    }
}

export class PlanningFieldServiceMapPopover extends CompleteMapController {
    async navigateTo(record) {
        await this.orm.call("planning.slot", "action_open_map_navigation", [[record.resId]], {
            context: this.props.context || {},
        });
    }
}

export class PlanningFieldServiceMapController extends CompleteMapController {
    static components = {
        ...CompleteMapController.components,
        Renderer: PlanningFieldServiceMapRenderer,
    };

    setup() {
        super.setup();
        this.popover = PlanningFieldServiceMapPopover;
    }

    async onNavigateClick(record) {
        await this.orm.call("planning.slot", "action_open_map_navigation", [[record.resId]], {
            context: this.props.context || {},
        });
    }

    async onStartClick(record) {
        await this.orm.call("planning.slot", "action_sign_in", [[record.resId]], {
            context: this.props.context || {},
        });
        await this.model.load();
    }

    async onCompleteClick(record) {
        await this.orm.call("planning.slot", "action_complete", [[record.resId]], {
            context: this.props.context || {},
        });
        await this.model.load();
    }
}

export class PlanningFieldServiceLiveMapModel extends PlanningFieldServiceMapModel {
    async load(params) {
        const result = await super.load(params);
        this.liveLocations = await this.orm.searchRead(
            "resource.resource",
            [["live_location_last_update", "!=", false]],
            ["name", "live_latitude", "live_longitude", "live_location_last_update"]
        );
        return result;
    }
}

export class PlanningFieldServiceLiveMapRenderer extends PlanningFieldServiceMapRenderer {
    get liveMarkers() {
        return (this.props.model && this.props.model.liveLocations) || [];
    }
}

export const planningFieldServiceMapView = {
    ...completeMapView,
    Controller: PlanningFieldServiceMapController,
    Model: PlanningFieldServiceMapModel,
};

export const planningFieldServiceLiveMapView = {
    ...completeMapView,
    Controller: PlanningFieldServiceMapController,
    Model: PlanningFieldServiceLiveMapModel,
    Renderer: PlanningFieldServiceLiveMapRenderer,
};

export class MapTimelineCommunicationPlugin {
    constructor() {
        this.selection = null;
    }
    setSelection(record) {
        this.selection = record;
        this._notify();
    }
    _notify() {
        if (this._listeners) {
            for (const listener of this._listeners) {
                listener(this.selection);
            }
        }
    }
    subscribe(listener) {
        this._listeners = this._listeners || [];
        this._listeners.push(listener);
    }
}

export class PlanningFieldServiceMapTimelineModel extends PlanningFieldServiceMapModel {}
export class PlanningFieldServiceMapTimelineRenderer extends PlanningFieldServiceMapRenderer {}
export class MapTimelineGanttModel {}
export class MapTimelineGanttRenderer {}
export class MapTimelineGanttSidePanel {}
export class MapTimelineGanttController {}

export class PlanningFieldServiceMapTimelineController extends PlanningFieldServiceMapController {
    setup() {
        super.setup();
        this.communication = new MapTimelineCommunicationPlugin();
    }
}

export const planningFieldServiceMapTimelineView = {
    ...completeMapView,
    Controller: PlanningFieldServiceMapTimelineController,
    Model: PlanningFieldServiceMapTimelineModel,
    Renderer: PlanningFieldServiceMapTimelineRenderer,
};

registry.category("views").add("planning_field_service_map", planningFieldServiceMapView);
registry.category("views").add("planning_field_service_live_map", planningFieldServiceLiveMapView);
registry.category("views").add("planning_field_service_map_timeline", planningFieldServiceMapTimelineView);
