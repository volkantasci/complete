// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Model, Spreadsheet, helpers, registries } from "@odoo/o-spreadsheet";
import { Component, markRaw, onWillStart, onWillUnmount, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const makeGuestUuid = () => helpers.UuidGenerator.uuidv4();
const sidePanels = registries.sidePanelRegistry;

const PUBLIC_ALLOWED_PANELS = new Set([
    "ConditionalFormatting",
    "ConditionalFormattingEditor",
    "DataValidation",
    "DataValidationEditor",
    "FindAndReplace",
    "Settings",
    "SplitToColumns",
    "TablePanel",
    "TableStyleEditorPanel",
    "CustomCurrency",
]);

class PublicUnavailablePanel extends Component {
    static template = "spreadsheet_edition.PublicUnavailablePanel";
}

// Guard restricted side panels when loaded in the public bundle
for (const panelKey of sidePanels.getKeys()) {
    if (!PUBLIC_ALLOWED_PANELS.has(panelKey)) {
        sidePanels.add(
            panelKey,
            { title: panelKey, Body: PublicUnavailablePanel },
            { force: true }
        );
    }
}

export class PublicCollaborativeSpreadsheet extends Component {
    static template = "spreadsheet_edition.PublicSpreadsheet";
    static components = { Spreadsheet };

    props = useProps({
        resModel: t.string(),
        resId: t.number(),
        accessToken: t.string(),
        shareId: t.number().optional(),
    });

    setup() {
        this.http = useService("http");
        this.collabService = useService("spreadsheet_collaborative");
        this.model = null;

        onWillStart(async () => {
            const payload = await this.http.get(
                `/spreadsheet/data/${this.props.resModel}/${this.props.resId}/${this.props.accessToken}`
            );
            const transportService = this.collabService.makeChannel({
                resModel: this.props.resModel,
                resId: this.props.resId,
                shareId: this.props.shareId || null,
                accessToken: this.props.accessToken,
            });
            const model = new Model(
                payload.data || {},
                {
                    mode: payload.has_write_access ? "normal" : "readonly",
                    transportService,
                    client: { id: makeGuestUuid(), name: "Guest" },
                    custom: {
                        isSharedExternally:
                            payload.is_shared_externally !== undefined
                                ? Boolean(payload.is_shared_externally)
                                : true,
                    },
                },
                payload.revisions || []
            );
            markRaw(model);
            this.model = model;
        });

        onWillUnmount(() => {
            if (this.model) {
                this.model.leaveSession();
            }
        });
    }
}

registry
    .category("public_components")
    .add("spreadsheet_edition.PublicSpreadsheet", PublicCollaborativeSpreadsheet);
