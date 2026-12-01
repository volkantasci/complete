// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class KnowledgeCalendarConfigDialog extends Component {
    static template = "knowledge.CalendarConfigDialog";
    static components = { Dialog };

    props = useProps({
        propertiesDefinition: t.array().optional([]),
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        const defs = this.props.propertiesDefinition || [];
        const dateDefs = defs.filter((d) => ["date", "datetime"].includes(d.type));
        const selectionDefs = defs.filter((d) => d.type === "selection");

        this.state = proxy({
            name: _t("Article Items Calendar"),
            dateStartProperty: dateDefs[0]?.name || "__create_date__",
            dateStopProperty: dateDefs[1]?.name || "",
            colorProperty: selectionDefs[0]?.name || "",
            defaultScale: "month",
            minTime: "08:00",
            maxTime: "20:00",
            showWeekends: true,
        });
    }

    get dateOptions() {
        const defs = (this.props.propertiesDefinition || []).filter((d) =>
            ["date", "datetime"].includes(d.type)
        );
        return [
            { name: "__create_date__", label: _t("Creation Date") },
            ...defs.map((d) => ({ name: d.name, label: d.string || d.name })),
        ];
    }

    get colorOptions() {
        const defs = (this.props.propertiesDefinition || []).filter((d) => d.type === "selection");
        return [
            { name: "", label: _t("None") },
            ...defs.map((d) => ({ name: d.name, label: d.string || d.name })),
        ];
    }

    async onConfirm() {
        await this.props.onConfirm({
            displayName: this.state.name.trim() || _t("Article Items Calendar"),
            dateStartProperty: this.state.dateStartProperty,
            dateStopProperty: this.state.dateStopProperty,
            colorProperty: this.state.colorProperty,
            defaultScale: this.state.defaultScale,
            minTime: this.state.minTime,
            maxTime: this.state.maxTime,
            showWeekends: this.state.showWeekends,
        });
        this.props.close();
    }
}
