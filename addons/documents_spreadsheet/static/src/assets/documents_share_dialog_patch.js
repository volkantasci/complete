// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { DocumentsShareDialog } from "@documents/components/documents_share_dialog";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(DocumentsShareDialog.prototype, {
    get isFrozenSpreadsheet() {
        return Boolean(this.props.doc && this.props.doc.handler === "frozen_spreadsheet");
    },

    get isAnySpreadsheet() {
        const h = this.props.doc && this.props.doc.handler;
        return h === "spreadsheet" || h === "frozen_spreadsheet";
    },

    get validationError() {
        const baseErr = super.validationError;
        if (baseErr) {
            return baseErr;
        }
        if (!this.isFrozenSpreadsheet) {
            return "";
        }
        const docTitle = this.props.doc.name || _("Frozen spreadsheet");
        const offenders = [];
        if (this.state.mode === "invite" && this.state.inviteRole === "edit") {
            for (const invId of this.state.selectedInviteIds) {
                offenders.push(this.getInviteLabel(invId));
            }
            return _t(
                "Editor rights cannot be granted on read-only frozen spreadsheet “%(sheet)s” (%(names)s).",
                { sheet: docTitle, names: offenders.join(", ") || _("invited recipients") }
            );
        }
        if (this.state.accessInternal === "edit") {
            offenders.push(_t("Internal users"));
        }
        if (this.state.accessViaLink === "edit") {
            offenders.push(_t("Link visitors"));
        }
        for (const grant of this.state.grants || []) {
            if (!grant.removed && grant.role === "edit") {
                offenders.push(grant.partner_name || grant.group_name || _("Recipient"));
            }
        }
        if (offenders.length) {
            return _t(
                "“%(sheet)s” is a read-only frozen snapshot and does not allow editor access for: %(names)s.",
                { sheet: docTitle, names: offenders.join(", ") }
            );
        }
        return "";
    },

    get internalHint() {
        if (!this.isAnySpreadsheet) {
            return super.internalHint;
        }
        if (this.isFrozenSpreadsheet) {
            if (this.state.accessInternal === "view") {
                return _t("Internal users can inspect this frozen snapshot or download its Excel file.");
            }
            if (this.state.accessInternal === "edit") {
                return _t("Editing is unavailable on frozen spreadsheet snapshots.");
            }
            return _t("Restricted to explicitly granted people.");
        }
        if (this.state.accessInternal === "edit") {
            return _t("Internal users can open, calculate, edit collaboratively, or rename.");
        }
        if (this.state.accessInternal === "view") {
            return _t("Internal users can inspect values in read-only mode or copy it.");
        }
        return _t("Restricted to explicitly granted people.");
    },

    get linkHint() {
        if (!this.isAnySpreadsheet) {
            return super.linkHint;
        }
        if (this.isFrozenSpreadsheet) {
            if (this.state.accessViaLink === "view") {
                return _t("Anyone holding this link can open the frozen copy as read-only.");
            }
            if (this.state.accessViaLink === "edit") {
                return _t("Frozen snapshots cannot accept edits through shared links.");
            }
            return _t("Link sharing is turned off for external visitors.");
        }
        if (this.state.accessViaLink === "edit") {
            return _t("Anyone with this link can edit standard cells (sensitive Odoo queries are blocked).");
        }
        if (this.state.accessViaLink === "view") {
            return _t("Anyone with this link can open a read-only view of this spreadsheet.");
        }
        return _t("Link sharing is turned off for external visitors.");
    },
});
