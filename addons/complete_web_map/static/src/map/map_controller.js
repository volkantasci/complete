// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

function projectPoint(lat, lng, bounds, zoom = 1) {
    const padLat = Math.max((bounds.max_lat - bounds.min_lat) * 0.2, 0.25) / zoom;
    const padLng = Math.max((bounds.max_lng - bounds.min_lng) * 0.2, 0.25) / zoom;
    const minLat = bounds.min_lat - padLat;
    const maxLat = bounds.max_lat + padLat;
    const minLng = bounds.min_lng - padLng;
    const maxLng = bounds.max_lng + padLng;
    const xPct = ((lng - minLng) / Math.max(maxLng - minLng, 1e-6)) * 100;
    const yPct = (1 - (lat - minLat) / Math.max(maxLat - minLat, 1e-6)) * 100;
    return {
        x: Math.max(4, Math.min(96, xPct)),
        y: Math.max(6, Math.min(94, yPct)),
    };
}

export class CompleteMapController extends Component {
    static template = "complete_web_map.MapController";
    static components = { CogMenu, Layout, SearchBar };
    props = useProps({
        ...standardViewProps,
        archInfo: t.object(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.searchBarToggler = useSearchBarToggler();

        this.state = proxy({
            loading: true,
            data: null,
            selectedId: null,
            zoom: 1,
            showRouting: this.props.archInfo.routing,
        });

        onWillStart(async () => {
            await this.loadData(this.props);
        });

        onWillUpdateProps(async (nextProps) => {
            await this.loadData(nextProps);
        });
    }

    async loadData(props = this.props) {
        this.state.loading = true;
        try {
            const result = await this.orm.call(
                props.resModel,
                "complete_map_read",
                [
                    props.domain || [],
                    props.archInfo.partnerField,
                    props.archInfo.displayFields,
                    props.archInfo.defaultOrder,
                    props.archInfo.limit,
                    this.state.showRouting,
                ],
                { context: props.context || {} }
            );
            this.state.data = result;
            if (result.pins.length && !result.pins.some((p) => p.id === this.state.selectedId)) {
                this.state.selectedId = result.pins[0].id;
            }
        } finally {
            this.state.loading = false;
        }
    }

    get projectedPins() {
        if (!this.state.data || !this.state.data.pins.length) {
            return [];
        }
        const bounds = this.state.data.bounds;
        return this.state.data.pins.map((pin) => ({
            ...pin,
            pos: projectPoint(pin.lat, pin.lng, bounds, this.state.zoom),
        }));
    }

    get routePolyline() {
        if (!this.state.showRouting) {
            return "";
        }
        const pts = this.projectedPins;
        if (pts.length < 2) {
            return "";
        }
        return pts.map((p) => `${p.pos.x.toFixed(2)},${p.pos.y.toFixed(2)}`).join(" ");
    }

    get selectedPin() {
        if (!this.state.data) {
            return null;
        }
        return this.state.data.pins.find((p) => p.id === this.state.selectedId) || null;
    }

    selectPin(pinId) {
        this.state.selectedId = pinId;
    }

    adjustZoom(delta) {
        this.state.zoom = Math.max(0.5, Math.min(4, Number((this.state.zoom + delta).toFixed(2))));
    }

    resetZoom() {
        this.state.zoom = 1;
    }

    async toggleRouting() {
        this.state.showRouting = !this.state.showRouting;
        await this.loadData();
    }

    openRecord(recId) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: this.props.resModel,
            res_id: recId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    osmPinUrl(pin) {
        return `https://www.openstreetmap.org/?mlat=${pin.lat}&mlon=${pin.lng}#map=14/${pin.lat}/${pin.lng}`;
    }
}
