// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const { topbarComponentRegistry, topbarMenuRegistry } = oSpreadsheet.registries;

function resolveDocHost(env) {
    const custom = env && env.model && env.model.config && env.model.config.custom;
    const host = custom && custom.spreadsheetAction;
    return host && host.isDocumentSpreadsheet ? host : null;
}

export class DocumentsTopbarShareButton extends Component {
    static template = "documents_spreadsheet.DocumentsTopbarShareButton";

    get host() {
        return resolveDocHost(this.env);
    }

    get isExternallyShared() {
        const h = this.host;
        return Boolean(h && h.state && h.state.isSharedExternally);
    }

    get externalTooltip() {
        return _t(
            "Shared externally via link or portal access. Restricted Odoo live formulas are disabled."
        );
    }

    onClickShare() {
        const h = this.host;
        if (h) {
            h.openDocumentsShare();
        }
    }
}

topbarComponentRegistry.add(
    "documents_share_button",
    {
        component: DocumentsTopbarShareButton,
        sequence: 25,
        isVisible(env) {
            const host = resolveDocHost(env);
            return Boolean(host && !env.isSmall && !host.state.isArchived && !host.state.isFrozen);
        },
    },
    { force: true }
);

topbarMenuRegistry
    .addChild(
        "share",
        ["file"],
        {
            name: _t("Share"),
            sequence: 30,
            isVisible(env) {
                const host = resolveDocHost(env);
                return Boolean(host && !env.isSmall && !host.state.isArchived);
            },
            icon: "documents_spreadsheet.Icon.SHARE",
        },
        { force: true }
    )
    .addChild(
        "share_share",
        ["file", "share"],
        {
            name: _t("Share"),
            sequence: 10,
            execute: (env) => resolveDocHost(env)?.openDocumentsShare(),
            icon: "documents_spreadsheet.Icon.SHARE",
        },
        { force: true }
    )
    .addChild(
        "freeze_and_share",
        ["file", "share"],
        {
            name: _t("Freeze and share"),
            sequence: 20,
            isVisible(env) {
                const host = resolveDocHost(env);
                return Boolean(host && !host.state.isFrozen);
            },
            execute: (env) => resolveDocHost(env)?.freezeAndShareSpreadsheet(),
            icon: "documents_spreadsheet.Icon.FREEZE",
        },
        { force: true }
    )
    .addChild(
        "move_to_trash",
        ["file"],
        {
            name: _t("Move to trash"),
            sequence: 75,
            isVisible(env) {
                const host = resolveDocHost(env);
                return Boolean(host && !env.isSmall && !host.state.isArchived && !env.model.getters.isReadonly());
            },
            execute: (env) => resolveDocHost(env)?.moveToTrash(),
            icon: "documents_spreadsheet.Icon.TRASH",
        },
        { force: true }
    );
